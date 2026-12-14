import streamlit as st
import pandas as pd
import io
import re
from datetime import datetime

st.title("Deliveroo Raw Data Generator")

# ============================================================
# DATE LOGIC
# ============================================================

today = datetime.today()
today_str = today.strftime("%d.%m.%y")

# ============================================================
# INSTRUCTIONS
# ============================================================

st.write("""
1. Export data and upload export file
2. Upload the last Deliveroo Raw Data file
3. The tool will automatically remove previously reported audits
4. Tesco Whoosh audits are included in weekly reports and left out of monthly reports
5. Download the updated Deliveroo Raw Data file
""")

# ============================================================
# EXPORT FORMAT NORMALISATION
# ============================================================

QUESTION_ID_PREFIX = re.compile(r"^Q\d+\s*-\s*")


def is_new_export_format(columns):
    return any(QUESTION_ID_PREFIX.match(str(c)) for c in columns)


def normalise_export_columns(df):
    names = [QUESTION_ID_PREFIX.sub("", str(c)) for c in df.columns]

    merged = {}
    for position, name in enumerate(names):
        values = df.iloc[:, position]
        if name not in merged:
            merged[name] = values
        else:
            existing = merged[name]
            merged[name] = existing.where(existing.str.strip() != "", values)

    return pd.DataFrame(merged, index=df.index)

# ============================================================
# MAPPING HELPERS
# ============================================================

RETAILER_QUESTION = "Which retailer did you place your order with?"
SHOP_NAME_QUESTIONS = [
    "What is the name of the restaurant/shop you made the purchase from?",
    "What is the name of the shop you made the purchase from?"
]


def map_retailer_name(row):
    retailer = str(row.get(RETAILER_QUESTION, "")).strip()

    # The free-text shop question is only answered when "Other" is selected.
    # Older exports do not contain the retailer question, so they continue to
    # fall back to the original shop-name question.
    if retailer and retailer.casefold() != "other":
        return retailer

    for col in SHOP_NAME_QUESTIONS:
        value = str(row.get(col, "")).strip()
        if value:
            return value

    return ""


def first_answer(*questions):
    """Use the first of these questions that has an answer."""
    def pick(row):
        for question in questions:
            if question in row and pd.notna(row[question]):
                value = str(row[question]).strip()
                if value:
                    return value
        return ""
    return pick

# ============================================================
# COLUMN MAP - STANDARD DELIVEROO SURVEY
# ============================================================
# Report column -> export column.
# A list joins every answered column with " | ".
# None means the report column is left blank.

COLUMN_MAP = {
    "ORDER": "order_internal_id",
    "CLIENT": "client_name",
    "VISIT": "internal_id",
    "SITE": "site_internal_id",
    "PREMISES": "site_name",
    "SITE CODE": "site_code",
    "DATE OF VISIT": "date_of_visit",
    "TIME OF VISIT": "time_of_visit",
    "RESULT": "primary_result",
    "What is your age?": "What is your age?",
    "What is the name of the restaurant/shop you made the purchase from?": "__RETAILER_NAME__",
    "Please enter the  11-digit order number:": "Please enter the  11-digit order number:",
    "Please give details of the product that you purchased:": [
        "Please give details of the alcohol that you purchased:",
        "Please give details of the cigarettes that you purchased:",
        "Please give details of the e-cigarette that you purchased:",
        "Please give details of the CBD product that you purchased:",
        "Please give details of the age-restricted product you purchased:"
    ],
    "Did the rider ask for your ID?": "Did the rider ask for your ID?",
    "Did the rider check your ID?": "Did the rider check your ID?",
    "Did the rider ask for your date of birth?": "Did the rider ask for your date of birth?",
    "Did the rider hand you their phone to type in your date of birth?": "Did the rider hand you their phone to type in your date of birth?",
    "Did the rider hand over the product?": [
        "Did the rider hand over the alcohol?",
        "Did the rider hand over the cigarettes?",
        "Did the rider hand over the e-cigs?",
        "Did the rider hand over the CBD?"
    ],
    "Anything else important to note from your interaction with the rider?": "Anything else important to note from your interaction with the rider?",
    "What type of kit is the rider wearing?": "What type of kit is the rider wearing?",
    "If Deliveroo, which items are branded:": "If Deliveroo, which items are branded:",
    "If other, please provide details:": "If other, please provide details:",
    "What mode of transport was the rider using?": "What mode of transport was the rider using?",
    "Please provide details:": "Please provide details:",
    "Did the rider bring your delivery in a thermal bag?": "Did the rider bring your delivery in a thermal bag?",
    "Was there an age verification sticker on your order?": "Was there an age verification sticker on your order?",
    "Did the courier refer to the sticker?": "Did the courier refer to the sticker?",
    "Please use this space to explain anything unusual about your visit or to clarify any detail of your report:": "Please use this space to explain anything unusual about your visit or to clarify any detail of your report:",
    "Has the same rider delivered an age-restricted product to you and asked you for ID within the last month?": "Has the same rider delivered an age-restricted product to you and asked you for ID within the last month?",
    "Please describe the doorstep transaction:": "Please describe the doorstep transaction:",
    "Please confirm below whether or not you were asked for ID:": "Please confirm below whether or not you were asked for ID:"
}

# The report's columns and their order. These must not change.
REPORT_COLUMNS = list(COLUMN_MAP.keys())

# ============================================================
# COLUMN MAP - TESCO WHOOSH SURVEY
# ============================================================
# Tesco Whoosh audits use a different survey. Its answers are placed in the
# report column they best fit. Report columns with no matching Whoosh
# question are left blank (None).

WHOOSH_COLUMN_MAP = {
    "ORDER": "order_internal_id",
    "CLIENT": "client_name",
    "VISIT": "internal_id",
    "SITE": "site_internal_id",
    "PREMISES": "site_name",
    "SITE CODE": "site_code",
    "DATE OF VISIT": "date_of_visit",
    "TIME OF VISIT": "time_of_visit",
    "RESULT": "primary_result",
    "What is your age?": "What is your age?",
    "What is the name of the restaurant/shop you made the purchase from?": "__RETAILER_NAME__",
    "Please enter the  11-digit order number:": first_answer(
        "Please enter the order number (including any special characters):",
        "Please enter the  11-digit order number:"
    ),
    "Please give details of the product that you purchased:": [
        "Please give details of the age restricted product(s) purchased:"
    ],
    "Did the rider ask for your ID?": "Did the courier ask for ID?",
    "Did the rider check your ID?": None,
    "Did the rider ask for your date of birth?": "Did the courier ask for your date of birth?",
    "Did the rider hand you their phone to type in your date of birth?": "Did the courier hand you their phone to type in your date of birth?",
    "Did the rider hand over the product?": None,
    "Anything else important to note from your interaction with the rider?": None,
    "What type of kit is the rider wearing?": first_answer(
        "What brand of uniform did the courier have on?",
        "Was the courier wearing a branded uniform?"
    ),
    "If Deliveroo, which items are branded:": None,
    "If other, please provide details:": "Please explain what the courier was wearing instead of the branded uniform:",
    "What mode of transport was the rider using?": "What was the mode of transport used by the courier?",
    "Please provide details:": None,
    "Did the rider bring your delivery in a thermal bag?": None,
    "Was there an age verification sticker on your order?": None,
    "Did the courier refer to the sticker?": None,
    "Please use this space to explain anything unusual about your visit or to clarify any detail of your report:": "Please use this space to explain anything unusual about your visit or to clarify any detail of your report:",
    "Has the same rider delivered an age-restricted product to you and asked you for ID within the last month?": None,
    "Please describe the doorstep transaction:": "Please describe the doorstep transaction in full (include what the courier said to you, any substitutions, returns etc if applicable)?",
    "Please confirm below whether or not you were asked for ID:": "Please confirm below if the courier asked for ID?"
}

assert list(WHOOSH_COLUMN_MAP.keys()) == REPORT_COLUMNS, "Whoosh map must use the same report columns, in the same order"

# ============================================================
# TESCO WHOOSH DETECTION
# ============================================================
# An audit is treated as Tesco Whoosh if "Whoosh" appears in its order
# details (tokens, site name/code, visit info) or if it was completed on the
# Whoosh survey.

WHOOSH_KEYWORD = "whoosh"
WHOOSH_TEXT_FIELDS = ["tokens", "site_name", "site_code", "visit_info", "item_to_order"]
WHOOSH_SURVEY_QUESTIONS = [
    "Please enter the order number (including any special characters):",
    "Please describe the doorstep transaction in full (include what the courier said to you, any substitutions, returns etc if applicable)?",
    "Please confirm below if the courier asked for ID?",
]


def is_whoosh_audit(row):
    for field in WHOOSH_TEXT_FIELDS:
        if WHOOSH_KEYWORD in str(row.get(field, "")).casefold():
            return True
    for question in WHOOSH_SURVEY_QUESTIONS:
        if str(row.get(question, "")).strip():
            return True
    return False

# ============================================================
# MAPPING FUNCTION
# ============================================================


def map_value(row, mapping):
    if mapping is None:
        return ""
    if callable(mapping):
        return mapping(row)
    if mapping == "__RETAILER_NAME__":
        return map_retailer_name(row)
    if isinstance(mapping, list):
        vals = []
        for col in mapping:
            if col in row and pd.notna(row[col]):
                cleaned = str(row[col]).strip()
                if cleaned:
                    vals.append(cleaned)
        return " | ".join(vals)
    if isinstance(mapping, str):
        if mapping in row and pd.notna(row[mapping]):
            return str(row[mapping]).strip()
    return ""


def map_row(row, whoosh):
    column_map = WHOOSH_COLUMN_MAP if whoosh else COLUMN_MAP
    return {report_col: map_value(row, column_map[report_col]) for report_col in REPORT_COLUMNS}

# ============================================================
# REPORT TYPE AND OUTPUT FILE NAME
# ============================================================


def is_monthly_report(previous_filename):
    # Monthly files are named like "11. Deliveroo Raw Data November 2026.csv"
    return previous_filename[2:4] == ". "


def get_output_filename(previous_filename):
    try:
        if is_monthly_report(previous_filename):
            # Monthly format detected
            prev_month = datetime.today().replace(day=1)
            prev_month = prev_month.replace(month=prev_month.month - 1 if prev_month.month > 1 else 12,
                                            year=prev_month.year if prev_month.month > 1 else prev_month.year - 1)
            return prev_month.strftime("%m. Deliveroo Raw Data %B %Y.csv")
        else:
            # Weekly format
            return f"Deliveroo Raw Data {today_str}.csv"
    except:
        return f"Deliveroo Raw Data {today_str}.csv"

# ============================================================
# REPORT BUILDER
# ============================================================


def build_report(export_df, monthly):
    df = export_df.copy()
    if is_new_export_format(df.columns):
        df = normalise_export_columns(df)
    df = df.fillna("")

    # FILTERS
    df = df[df["primary_result"].str.strip().str.lower() != "abort"]
    df = df[df["site_internal_id"] != "SITE224854"]

    whoosh_mask = df.apply(is_whoosh_audit, axis=1).astype(bool) if len(df) else pd.Series(dtype=bool)

    # Tesco Whoosh audits are only included in the weekly reports
    whoosh_excluded = 0
    if monthly:
        whoosh_excluded = int(whoosh_mask.sum())
        df = df[~whoosh_mask]
        whoosh_mask = whoosh_mask[~whoosh_mask]

    # MAP TO FINAL FORMAT
    records = [map_row(row, bool(whoosh)) for (_, row), whoosh in zip(df.iterrows(), whoosh_mask)]
    final_df = pd.DataFrame(records, columns=REPORT_COLUMNS)

    whoosh_visits = set(final_df.loc[list(whoosh_mask), "VISIT"]) if len(final_df) else set()

    return final_df, whoosh_visits, whoosh_excluded

# ============================================================
# FILE UPLOADERS
# ============================================================

export_file = st.file_uploader("Upload audits_basic_data_export.csv", type=["csv"])
previous_file = st.file_uploader("Upload the most recent Deliveroo Raw Data file", type=["csv"])

# ============================================================
# MAIN LOGIC
# ============================================================

if export_file is not None and previous_file is not None:

    export_df = pd.read_csv(export_file, dtype=str).fillna("")
    monthly = is_monthly_report(previous_file.name)

    final_df, whoosh_visits, whoosh_excluded = build_report(export_df, monthly)

    # REMOVE ALREADY REPORTED AUDITS
    prev_df = pd.read_csv(previous_file, dtype=str).fillna("")

    if "VISIT" not in prev_df.columns:
        st.error("The uploaded previous file is not valid. It must contain a 'VISIT' column.")
        st.stop()

    prev_ids = set(prev_df["VISIT"].astype(str).str.strip())
    final_df = final_df[~final_df["VISIT"].astype(str).str.strip().isin(prev_ids)]

    # SUMMARY
    export_format = "new (with question IDs)" if is_new_export_format(export_df.columns) else "old"
    if monthly:
        st.info(f"Monthly report ({export_format} export format): "
                f"{len(final_df)} audit(s). {whoosh_excluded} Tesco Whoosh audit(s) left out.")
    else:
        whoosh_in_report = int(final_df["VISIT"].isin(whoosh_visits).sum())
        st.info(f"Weekly report ({export_format} export format): "
                f"{len(final_df)} audit(s), including {whoosh_in_report} Tesco Whoosh audit(s).")

    # PREVIEW
    st.subheader("Preview of Output")
    st.write(final_df)

    # DOWNLOAD
    output_buffer = io.BytesIO()
    final_df.to_csv(output_buffer, index=False, encoding="utf-8-sig")
    output_buffer.seek(0)

    output_filename = get_output_filename(previous_file.name)

    st.download_button(
        label="Download Deliveroo Raw Data CSV",
        data=output_buffer,
        file_name=output_filename,
        mime="text/csv"
    )
