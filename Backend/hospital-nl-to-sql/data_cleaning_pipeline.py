import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
import os
import io
import re as _re
import logging

logger = logging.getLogger("medical")

# ═══════════════════════════════════════════════════════════════
# CONFIGURATION
# OUTPUT_DIR can be overridden via the PIPELINE_OUTPUT_DIR env var.
# No input files are hardcoded — all files are passed in at runtime
# either via run_pipeline_for_files() (API) or CLI arguments.
# ═══════════════════════════════════════════════════════════════

OUTPUT_DIR = Path(os.getenv("PIPELINE_OUTPUT_DIR", Path(__file__).parent / "cleaned_data"))

# ═══════════════════════════════════════════════════════════════
# COLUMNS TO DROP
# ═══════════════════════════════════════════════════════════════

GLOBAL_DROPS = {
    'Field7':          '100% null every year — pure artifact',
    'Column1':         '100% null (2024 only)',
    'Column2':         '98.1% null (2023 only) — unnamed placeholder',
    'Column3':         '99.1% null (2023 only) — unnamed placeholder',
    'ward':            '100% null (2023 only)',
    'ICDEXCEL_NO_ID':  'Excel row counter (underscore variant)',
    'ICDEXCEL_NO.ID':  'Excel row counter (dot variant)',
    'Ser No':          'Excel sequence number',
    'S No':            'Internal serial number',
    'UNIT SUS NO':     'Administrative unit suspension code',
    'cat_ahr':         '64.7% null, 2021 only, redundant with category',
    'patient_status':  '100% constant "fresh" in 2023',
}

# ═══════════════════════════════════════════════════════════════
# VALUE STANDARDISATION MAPS
# ═══════════════════════════════════════════════════════════════

DISPOSAL_MAP = {
    'TRASFER': 'TRANSFER', 'TRANSFFER': 'TRANSFER', 'TRANSMER': 'TRANSFER',
    'Transferred to Military Hospital': 'TRANSFER',
    'TRANSFERRED TO ANOTHER UNIT': 'TRANSFER',
    'Transferred to Another Military Hospital': 'TRANSFER',
    'Transfer': 'TRANSFER', 'transfer': 'TRANSFER',
    'Discharged to Home': 'DSCHRGHOME', 'Discharge To Home': 'DSCHRGHOME',
    'DTH': 'DSCHRGHOME', 'DISCHARGED HOME': 'DSCHRGHOME',
    'Discharged to Unit': 'DSCHRGUNIT', 'Discharge to Unit': 'DSCHRGUNIT',
    'DTU': 'DSCHRGUNIT', 'DISCHARGED TO UNIT': 'DSCHRGUNIT',
    'Sick Leave': 'S/L', 'SICK LEAVE': 'S/L', 'Sick leave': 'S/L',
    'Death': 'DEATH', 'death': 'DEATH', 'DIED': 'DEATH',
    'MOUNDDEAD': 'FOUNDDEAD',
    'TRANCIVIL': 'TRANSCIVIL',
    'READMITY': 'READMITTED',
    '-1': None,
}

RELIGION_MAP = {
    'BUDHIST': 'BUDDHIST', 'BUDDIST': 'BUDDHIST', 'BUDDHAIST': 'BUDDHIST',
    'HIDU': 'HINDU',
    'CHRISTAIN': 'CHRISTIAN', 'CHRISTIA': 'CHRISTIAN',
    'OTHERCOMM': 'OTHER COMMUNITIES', 'OTHERS': 'OTHER COMMUNITIES',
    '[SIKH)': 'SIKH',
    'JEWISH': 'JEWS',
}

CATEGORY_MAP = {
    'Officer': 'OFFICER', 'officer': 'OFFICER',
    'or': 'OR',
}

MARITAL_STATUS_MAP = {
    'Married': 'MARRIED', 'married': 'MARRIED', 'M': 'MARRIED',
    'Single': 'SINGLE', 'single': 'SINGLE',
    'Seperated': 'SEPARATED', 'SEPERATED': 'SEPARATED',
    'WIDOWED': 'WIDOW',
    'DIVORCEE': 'DIVORCED', 'Divorcee': 'DIVORCED',
    '-1': None,
    'UNKNOWN': None, 'Unknown': None,
}

ADMSN_TYPE_MAP = {
    'TRANSFFER': 'TRANSFER',
    'MRESH': 'FRESH', 'Fresh': 'FRESH', 'fresh': 'FRESH',
    'MOUNDDEAD': 'FOUNDDEAD', 'FOUND DEAD': 'FOUNDDEAD', 'FOUND_DEAD': 'FOUNDDEAD',
    'TRANCIVIL': 'TRANSCIVIL',
    '-1': None,
    'r': None,
    'TRANSFER ': 'TRANSFER',
}

ADMISSION_MAP = {
    'OLD/REVIEW': 'OLD/REFERRED',
    'OLD/REFERED': 'OLD/REFERRED',
}

NBB_MAP = {'y': 'Y'}

RANK_MAP = {
    'Nk': 'NK', 'NAIK': 'NK', 'naik': 'NK',
    'HAV': 'Hav', 'HAVILDAR': 'Hav',
    'SEPOY': 'Sep', 'sepoy': 'Sep',
}

# ═══════════════════════════════════════════════════════════════
# ICD CHAPTER MAPPING
# ═══════════════════════════════════════════════════════════════

ICD_CHAPTER_NAMES = {
    'A': 'Infectious & Parasitic Diseases',
    'B': 'Infectious & Parasitic Diseases',
    'C': 'Neoplasms',
    'D': 'Blood & Immune Disorders / Neoplasms',
    'E': 'Endocrine, Nutritional & Metabolic',
    'F': 'Mental & Behavioural Disorders',
    'G': 'Nervous System Diseases',
    'H': 'Eye & Ear Diseases',
    'I': 'Circulatory System Diseases',
    'J': 'Respiratory System Diseases',
    'K': 'Digestive System Diseases',
    'L': 'Skin & Subcutaneous Diseases',
    'M': 'Musculoskeletal & Connective Tissue',
    'N': 'Genitourinary System Diseases',
    'O': 'Pregnancy, Childbirth & Puerperium',
    'P': 'Perinatal Conditions',
    'Q': 'Congenital Malformations',
    'R': 'Symptoms & Abnormal Findings',
    'S': 'Injury (Body Region)',
    'T': 'Injury (Poisoning, Effects)',
    'U': 'Special Purpose Codes (COVID etc.)',
    'V': 'External Causes - Transport',
    'W': 'External Causes - Falls/Exposure',
    'X': 'External Causes - Other',
    'Y': 'External Causes - Medical/Surgical',
    'Z': 'Health Services & Examinations',
}

RANK_TIER_MAP = {
    'Sep': 'ENLISTED', 'NK': 'ENLISTED', 'Hav': 'ENLISTED',
    'L/NK': 'ENLISTED', 'L/HAV': 'ENLISTED',
    'Rfn': 'ENLISTED', 'Cfn': 'ENLISTED', 'Spr': 'ENLISTED',
    'Sigmn': 'ENLISTED', 'Dvr': 'ENLISTED', 'Gnr': 'ENLISTED',
    'SWR': 'ENLISTED', 'Sap': 'ENLISTED', 'Pnr': 'ENLISTED',
    'HMT': 'ENLISTED', 'CMH': 'ENLISTED', 'DFR': 'ENLISTED',
    'Nb/Sub': 'JCO', 'Sub': 'JCO', 'S/Maj': 'JCO', 'Sub Maj': 'JCO',
    'Lt': 'OFFICER', 'Capt': 'OFFICER', 'Major': 'OFFICER', 'Maj': 'OFFICER',
    'Lt Col': 'OFFICER', 'Col': 'OFFICER', 'Brig': 'OFFICER',
    'Maj Gen': 'OFFICER', 'Lt Gen': 'OFFICER', 'Gen': 'OFFICER',
    'Cadet': 'SPECIALIST', 'Rect': 'SPECIALIST', 'MNS': 'SPECIALIST',
    'other': 'SPECIALIST',
}

# ═══════════════════════════════════════════════════════════════
# AUDIT LOGGING
# Uses Python logging instead of print() for API compatibility
# ═══════════════════════════════════════════════════════════════

AUDIT = []


def log(msg=""):
    logger.info(msg)
    AUDIT.append(str(msg))


def section(title):
    log(f"\n{'='*70}")
    log(f"  {title}")
    log(f"{'='*70}")


# ═══════════════════════════════════════════════════════════════
# STEP 1: LOAD + ADD data_year + RENAME + DROP JUNK
# ═══════════════════════════════════════════════════════════════

def _common_drops(df):
    to_drop = [c for c in GLOBAL_DROPS if c in df.columns]
    if to_drop:
        df.drop(columns=to_drop, inplace=True)
        log(f"    Dropped {len(to_drop)} junk columns: {to_drop}")
    return df


def _common_renames(df):
    rename_map = {}
    for old, new in [
        ('RELATION', 'relation'), ('ADMISSION', 'admission'),
        ('MH', 'mh'), ('LOCATION', 'location'), ('Command', 'command'),
        ('Area/ Corps', 'area_corps'), ('ICD NO', 'icd_no'),
        ('DIAGNOSIS', 'diagnosis'), ('CATEGORY', 'category'),
    ]:
        if old in df.columns:
            rename_map[old] = new
    if rename_map:
        df.rename(columns=rename_map, inplace=True)
    return df


def load_year(year, path):
    section(f"LOADING {year} — {Path(path).name}")
    df = pd.read_excel(path, engine='openpyxl')
    log(f"  Raw shape: {df.shape[0]:,} rows × {df.shape[1]} cols")

    df['data_year'] = year

    if year == 2024:
        df.columns = [c.lower() if c != 'data_year' else c for c in df.columns]
        log("    2024: lowercased all column names")

    # Case-insensitive drop
    cols_lower = {c.lower(): c for c in df.columns}
    to_drop = []
    for junk_col in GLOBAL_DROPS:
        junk_lower = junk_col.lower()
        if junk_lower in cols_lower:
            to_drop.append(cols_lower[junk_lower])
    if to_drop:
        df.drop(columns=to_drop, inplace=True, errors='ignore')
        log(f"    Dropped {len(to_drop)} junk columns")

    if year == 2021:
        df.rename(columns={
            'ID1': 'id1',
            'Sheet1_ID': 'sheet1_id',
            'MIL HOSP_ID': 'mil_hosp_id',
        }, inplace=True)
        _common_renames(df)
        for col in ['persnl_marital_status', 'records_office']:
            if col not in df.columns:
                df[col] = np.nan
        if 'diagnosis_final' in df.columns:
            df.drop(columns=['diagnosis_final'], inplace=True)

    elif year == 2022:
        if 'diagnosis_final' in df.columns and 'diagnosis_code1d' in df.columns:
            mask = df['diagnosis_final'].notna() & (df['diagnosis_final'] != df['diagnosis_code1d'])
            n_diff = mask.sum()
            if 'icd_cause_code1d' not in df.columns:
                df['icd_cause_code1d'] = np.nan
            df.loc[mask, 'icd_cause_code1d'] = df.loc[mask, 'diagnosis_final']
            df.drop(columns=['diagnosis_final'], inplace=True)
            log(f"    2022: diagnosis_final → icd_cause_code1d for {n_diff:,} differing rows")
        else:
            if 'diagnosis_final' in df.columns:
                df.drop(columns=['diagnosis_final'], inplace=True)

        df.rename(columns={
            'ICDEXCEL_NO.ID': '_drop_icd', 'ID1': 'id1',
            'Sheet1.ID': 'sheet1_id', 'MIL HOSP.ID': 'mil_hosp_id',
        }, inplace=True)
        _common_renames(df)
        df.drop(columns=[c for c in df.columns if c.startswith('_drop')], inplace=True, errors='ignore')
        for col in ['station', 'persnl_sex', 'admsn_dschrg_flag_d']:
            if col not in df.columns:
                df[col] = np.nan

    elif year == 2023:
        if 'icd_code_final' in df.columns:
            null_before = df['diagnosis_code1d'].isna().sum() if 'diagnosis_code1d' in df.columns else 0
            df['diagnosis_code1d'] = df['icd_code_final']
            df.drop(columns=['icd_code_final'], inplace=True)
            log(f"    2023: icd_code_final → diagnosis_code1d (was {null_before:,} nulls, "
                f"now {df['diagnosis_code1d'].isna().sum():,} nulls)")

        if 'Sheet1.ID' in df.columns:
            df.drop(columns=['Sheet1.ID'], inplace=True)
        if 'Sheet1_ID' in df.columns:
            df.rename(columns={'Sheet1_ID': 'sheet1_id'}, inplace=True)
        if 'MIL HOSP.ID' in df.columns:
            df.drop(columns=['MIL HOSP.ID'], inplace=True)
        if 'MIL HOSP_ID' in df.columns:
            df.rename(columns={'MIL HOSP_ID': 'mil_hosp_id'}, inplace=True)

        for c in ['ICDEXCEL_NO.ID', 'ICDEXCEL_NO_ID']:
            if c in df.columns:
                df.drop(columns=[c], inplace=True)

        _common_renames(df)
        for col in ['id1', 'religion', 'dist_origin', 'state_origin',
                     'persnl_marital_status', 'records_office',
                     'admsn_dschrg_flag_d', 'diagnosis_code1a',
                     'icd_cause_code1a', 'icd_cause_code1d',
                     'icd_cause_code2d', 'diagnosis_code2d']:
            if col not in df.columns:
                df[col] = np.nan

    elif year == 2024:
        df.rename(columns={
            'diagnosis_code': 'diagnosis_code1d',
            'sheet1.id': 'sheet1_id',
            'mil hosp.id': 'mil_hosp_id',
            'area/ corps': 'area_corps',
            'icd no': 'icd_no',
        }, inplace=True)
        for col in ['id1', 'age_month', 'age_days', 'marital_status',
                     'station', 'arm_corps', 'religion', 'dist_origin', 'state_origin',
                     'records_office', 'persnl_marital_status', 'persnl_unit_desc',
                     'admsn_dschrg_flag_d', 'diagnosis_code1a',
                     'icd_cause_code1a', 'icd_cause_code1d',
                     'icd_cause_code2d', 'diagnosis_code2d']:
            if col not in df.columns:
                df[col] = np.nan

    log(f"  After normalise: {df.shape[0]:,} rows × {df.shape[1]} cols")
    return df


# ═══════════════════════════════════════════════════════════════
# STEP 2: VALUE STANDARDISATION
# ═══════════════════════════════════════════════════════════════

def _apply_map(series, mapping, col_name):
    """Apply a value standardisation map to a Series.

    None values in the mapping are converted to np.nan so the column
    stays as a uniform object/string dtype rather than mixing Python
    None with str, which breaks numeric comparisons downstream.
    """
    if series is None or len(series) == 0:
        return series
    # Replace Python None sentinels with np.nan for type safety
    safe_mapping = {k: (np.nan if v is None else v) for k, v in mapping.items()}
    mask = series.isin(safe_mapping.keys())
    n_changed = mask.sum()
    if n_changed > 0:
        series = series.replace(safe_mapping)
        log(f"    {col_name}: standardised {n_changed:,} values")
    return series


def standardise_values(df):
    section("VALUE STANDARDISATION")

    if 'disposal' in df.columns:
        df['disposal'] = _apply_map(df['disposal'], DISPOSAL_MAP, 'disposal')
    if 'religion' in df.columns:
        df['religion'] = _apply_map(df['religion'], RELIGION_MAP, 'religion')
    if 'category' in df.columns:
        df['category'] = _apply_map(df['category'], CATEGORY_MAP, 'category')
    if 'marital_status' in df.columns:
        df['marital_status'] = _apply_map(df['marital_status'], MARITAL_STATUS_MAP, 'marital_status')
    if 'admsn_type' in df.columns:
        df['admsn_type'] = _apply_map(df['admsn_type'], ADMSN_TYPE_MAP, 'admsn_type')
    if 'admission' in df.columns:
        df['admission'] = _apply_map(df['admission'], ADMISSION_MAP, 'admission')
    if 'nbb' in df.columns:
        df['nbb'] = _apply_map(df['nbb'], NBB_MAP, 'nbb')
    if 'rank' in df.columns:
        df['rank'] = _apply_map(df['rank'], RANK_MAP, 'rank')

    if 'admsn_dschrg_flag_d' in df.columns:
        bad_mask = df['admsn_dschrg_flag_d'].isin(['W19', 'S4D'])
        n_bad = bad_mask.sum()
        if n_bad > 0:
            df.loc[bad_mask, 'admsn_dschrg_flag_d'] = np.nan
            log(f"    admsn_dschrg_flag_d: {n_bad} bad values → NULL")

    return df


# ═══════════════════════════════════════════════════════════════
# STEP 3: DATE SANITISATION
# ═══════════════════════════════════════════════════════════════

def sanitise_dates(df):
    section("DATE SANITISATION")

    df['admsn_date'] = pd.to_datetime(df['admsn_date'], errors='coerce').astype('datetime64[ns]')
    df['dschrg_date'] = pd.to_datetime(df['dschrg_date'], errors='coerce').astype('datetime64[ns]')

    bad_dschrg = df['dschrg_date'] < pd.Timestamp('2000-01-01')
    n_bad_dschrg = bad_dschrg.sum()
    if n_bad_dschrg > 0:
        df.loc[bad_dschrg, 'dschrg_date'] = pd.NaT
        log(f"  dschrg_date < 2000: {n_bad_dschrg:,} rows → NaT (epoch artifacts)")

    bad_admsn = df['admsn_date'] < pd.Timestamp('2019-01-01')
    n_bad_admsn = bad_admsn.sum()
    if n_bad_admsn > 0:
        genuine_long_stay = bad_admsn & df['dschrg_date'].notna() & (df['dschrg_date'] >= pd.Timestamp('2020-01-01'))
        truly_bad = bad_admsn & ~genuine_long_stay
        df.loc[truly_bad, 'admsn_date'] = pd.NaT
        log(f"  admsn_date < 2019: {genuine_long_stay.sum():,} kept (long-stay), {truly_bad.sum():,} → NaT")

    bad_future = df['dschrg_date'] > pd.Timestamp('2025-06-01')
    n_future = bad_future.sum()
    if n_future > 0:
        df.loc[bad_future, 'dschrg_date'] = pd.NaT
        log(f"  dschrg_date > 2025-06: {n_future:,} rows → NaT (future dates)")

    return df


# ═══════════════════════════════════════════════════════════════
# STEP 4: LOS RECOMPUTATION
# ═══════════════════════════════════════════════════════════════

def compute_los(df):
    section("LOS RECOMPUTATION")

    if 'days' in df.columns:
        non_null = df['days'].notna().sum()
        log(f"  Dropped original 'days' column ({non_null:,} non-null values)")
        df.drop(columns=['days'], inplace=True)

    df['los_days'] = pd.to_numeric(
        (df['dschrg_date'] - df['admsn_date']).dt.days,
        errors='coerce'
    )
    # Ensure float so < 0 comparison never hits int-vs-str TypeError
    df['los_days'] = df['los_days'].astype(float)

    neg_mask = df['los_days'] < 0
    n_neg = neg_mask.sum()
    if n_neg > 0:
        df.loc[neg_mask, 'los_days'] = np.nan
        log(f"  Negative LOS: {n_neg:,} rows → NULL")

    valid = df['los_days'].dropna()
    log(f"  LOS stats ({len(valid):,} valid): min={valid.min():.0f} max={valid.max():.0f} "
        f"mean={valid.mean():.1f} median={valid.median():.0f}")
    log(f"  Zero (same-day): {(valid == 0).sum():,}  NULL: {df['los_days'].isna().sum():,}")

    return df


# ═══════════════════════════════════════════════════════════════
# STEP 5: nbb_weight OUTLIER FIXING
# ═══════════════════════════════════════════════════════════════

def fix_nbb_weight(df):
    section("NBB_WEIGHT OUTLIER FIXING")

    if 'nbb_weight' not in df.columns or 'nbb' not in df.columns:
        log("  Skipped — columns not present")
        return df

    df['nbb_weight'] = pd.to_numeric(df['nbb_weight'], errors='coerce').astype(float)

    big_newborn = (df['nbb_weight'] > 6000) & (df['nbb'] == 'Y')
    n_big = big_newborn.sum()
    if n_big > 0:
        df.loc[big_newborn, 'nbb_weight'] = df.loc[big_newborn, 'nbb_weight'] / 10
        log(f"  nbb_weight > 6000g & nbb=Y: {n_big:,} rows divided by 10")

    zero_newborn = (df['nbb_weight'] == 0) & (df['nbb'] == 'Y')
    n_zero = zero_newborn.sum()
    if n_zero > 0:
        df.loc[zero_newborn, 'nbb_weight'] = np.nan
        log(f"  nbb_weight = 0 & nbb=Y: {n_zero:,} rows → NULL")

    non_newborn = df['nbb'] != 'Y'
    n_nn = (non_newborn & df['nbb_weight'].notna()).sum()
    if n_nn > 0:
        df.loc[non_newborn, 'nbb_weight'] = np.nan
        log(f"  nbb_weight for nbb!=Y: {n_nn:,} rows → NULL")

    log(f"  Final nbb_weight: {df['nbb_weight'].notna().sum():,} valid values")
    return df


# ═══════════════════════════════════════════════════════════════
# STEP 6: AGE CORRECTIONS
# ═══════════════════════════════════════════════════════════════

def fix_ages(df):
    section("AGE CORRECTIONS")

    df['age_year'] = pd.to_numeric(df['age_year'], errors='coerce')
    if 'age_month' in df.columns:
        df['age_month'] = pd.to_numeric(df['age_month'], errors='coerce')
    if 'age_days' in df.columns:
        df['age_days'] = pd.to_numeric(df['age_days'], errors='coerce').astype(float)

    if 'age_month' in df.columns:
        rollover = df['age_month'] == 12
        n_roll = rollover.sum()
        if n_roll > 0:
            df.loc[rollover, 'age_year'] = df.loc[rollover, 'age_year'] + 1
            df.loc[rollover, 'age_month'] = 0
            log(f"  age_month=12 rollover: {n_roll:,} rows corrected")

    if 'age_days' in df.columns:
        neg_days = df['age_days'] < 0
        n_neg = neg_days.sum()
        if n_neg > 0:
            df.loc[neg_days, 'age_days'] = np.nan
            log(f"  Negative age_days: {n_neg:,} rows → NULL")

    if 'persnl_age_year' in df.columns:
        df['persnl_age_year'] = pd.to_numeric(df['persnl_age_year'], errors='coerce')
        neg_persnl = df['persnl_age_year'] < 0
        if neg_persnl.sum() > 0:
            df.loc[neg_persnl, 'persnl_age_year'] = np.nan
            log(f"  Negative persnl_age_year: {neg_persnl.sum():,} rows → NULL")

    if 'service_years' in df.columns:
        df['service_years'] = pd.to_numeric(df['service_years'], errors='coerce').astype(float)
        bad_svc = df['service_years'] > 50
        n_bad = bad_svc.sum()
        if n_bad > 0:
            df.loc[bad_svc, 'service_years'] = np.nan
            log(f"  service_years > 50: {n_bad:,} rows → NULL")

    return df


# ═══════════════════════════════════════════════════════════════
# STEP 7: STATION NORMALISATION
# ═══════════════════════════════════════════════════════════════

def normalise_stations(df):
    section("STATION NORMALISATION")

    if 'station' not in df.columns:
        log("  Skipped — column not present")
        return df

    df['station'] = (
        df['station']
        .fillna('')
        .astype(str)
        .str.strip()
        .str.upper()
    )
    df.loc[df['station'].isin(['NAN', 'NONE', '', '-1', 'NA']), 'station'] = np.nan

    apo_pattern = _re.compile(r'C/?O\s*(\d+)\s*APO', _re.IGNORECASE)
    valid_mask = df['station'].notna()
    apo_fixed = df.loc[valid_mask, 'station'].str.replace(
        apo_pattern, lambda m: f"CO_{m.group(1)}_APO", regex=True
    )
    n_apo = (apo_fixed != df.loc[valid_mask, 'station']).sum()
    df.loc[valid_mask, 'station'] = apo_fixed

    hq_map = {
        'HQ SOUTHERN COMMAND': 'HQ_SC',
        'HQ WESTERN COMMAND': 'HQ_WC',
        'HQ EASTERN COMMAND': 'HQ_EC',
        'HQ NORTHERN COMMAND': 'HQ_NC',
        'HQ CENTRAL COMMAND': 'HQ_CC',
    }
    n_hq = 0
    for variant, canonical in hq_map.items():
        mask = df['station'] == variant
        n_hq += mask.sum()
        df.loc[mask, 'station'] = canonical

    log(f"  APO codes normalised: {n_apo:,}")
    log(f"  HQ variants normalised: {n_hq:,}")
    log(f"  Unique stations after cleanup: {df['station'].nunique():,}")
    return df


# ═══════════════════════════════════════════════════════════════
# STEP 8A: HOSPITAL METADATA RECOVERY
# ═══════════════════════════════════════════════════════════════

def recover_hospital_metadata(df):
    section("HOSPITAL METADATA RECOVERY")

    hosp_cols = ['command', 'area_corps', 'mh', 'location', 'mil_hosp_id']
    lookup_src = df[['medical_unit'] + [c for c in hosp_cols if c in df.columns]].dropna(subset=['medical_unit'])

    lookup = {}
    for col in hosp_cols:
        if col not in df.columns:
            continue
        valid = lookup_src[['medical_unit', col]].dropna()
        if len(valid) > 0:
            modes = valid.groupby('medical_unit')[col].agg(
                lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else np.nan
            )
            lookup[col] = modes

    log(f"  Built lookup from {lookup_src['medical_unit'].nunique():,} unique medical_units")

    for col in hosp_cols:
        if col in lookup and col in df.columns:
            before = df[col].isna().sum()
            filled = df['medical_unit'].map(lookup[col])
            df[col] = df[col].fillna(filled)
            recovered = before - df[col].isna().sum()
            if recovered > 0:
                log(f"  {col}: recovered {recovered:,} nulls")

    return df


# ═══════════════════════════════════════════════════════════════
# STEP 8B: FEATURE ENGINEERING
# ═══════════════════════════════════════════════════════════════

def engineer_features(df):
    section("FEATURE ENGINEERING")

    # 1. age_group
    bins = [-1, 0, 1, 10, 18, 30, 40, 50, 60, 200]
    labels = ['NEONATE', 'INFANT', 'CHILD', 'ADOLESCENT', 'YOUNG_ADULT',
              'MID_CAREER', 'SENIOR', 'PRE_RETIREMENT', 'ELDERLY']
    df['age_group'] = pd.cut(df['age_year'], bins=bins, labels=labels, right=True)
    df['age_group'] = df['age_group'].astype(str).replace('nan', np.nan)
    log(f"  age_group: {df['age_group'].notna().sum():,} classified")

    # 2. age_composite_days — cast to float64 before arithmetic to avoid
    # mixed-type issues when columns contain pandas nullable Int64 or NaN.
    age_y = pd.to_numeric(df['age_year'], errors='coerce').fillna(0).astype(float)
    age_m = pd.to_numeric(df['age_month'], errors='coerce').fillna(0).astype(float) if 'age_month' in df.columns else 0.0
    age_d = pd.to_numeric(df['age_days'],  errors='coerce').fillna(0).astype(float) if 'age_days'  in df.columns else 0.0
    composite = (age_y * 365 + age_m * 30 + age_d).round().astype('Int64')
    # Null out rows where age_year itself was missing
    composite[df['age_year'].isna()] = pd.NA
    df['age_composite_days'] = composite
    log(f"  age_composite_days: {df['age_composite_days'].notna().sum():,} rows")

    # 3. los_category
    def los_cat(d):
        if pd.isna(d): return np.nan
        if d == 0: return 'SAME_DAY'
        if d <= 3: return 'SHORT'
        if d <= 10: return 'MEDIUM'
        if d <= 30: return 'LONG'
        if d <= 90: return 'VERY_LONG'
        return 'CHRONIC'
    df['los_category'] = df['los_days'].apply(los_cat)
    log(f"  los_category: {df['los_category'].notna().sum():,} classified")

    # 4. icd_chapter
    df['icd_chapter'] = df['diagnosis_code1d'].astype(str).str[0].str.upper()
    df.loc[df['diagnosis_code1d'].isna(), 'icd_chapter'] = np.nan
    valid_chapters = set(ICD_CHAPTER_NAMES.keys())
    df.loc[~df['icd_chapter'].isin(valid_chapters), 'icd_chapter'] = np.nan
    log(f"  icd_chapter: {df['icd_chapter'].notna().sum():,} extracted")

    # 5. icd_chapter_name
    df['icd_chapter_name'] = df['icd_chapter'].map(ICD_CHAPTER_NAMES)
    log(f"  icd_chapter_name: {df['icd_chapter_name'].notna().sum():,} mapped")

    # 6. diagnosis_filled
    if 'diagnosis' in df.columns and 'icd_no' in df.columns:
        matched = df[df['diagnosis'].notna() & df['icd_no'].notna()][['icd_no', 'diagnosis']]
        if len(matched) > 0:
            icd_to_diag = matched.groupby('icd_no')['diagnosis'].agg(
                lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else np.nan
            )
            log(f"  Built ICD→diagnosis lookup: {len(icd_to_diag):,} codes")
            df['diagnosis_filled'] = df['diagnosis'].fillna(df['icd_no'].map(icd_to_diag))
        else:
            df['diagnosis_filled'] = df.get('diagnosis', np.nan)
    else:
        df['diagnosis_filled'] = df.get('diagnosis', np.nan)

    if 'diagnosis' in df.columns:
        before_null = df['diagnosis'].isna().sum()
        after_null = df['diagnosis_filled'].isna().sum()
        log(f"  diagnosis_filled: recovered {before_null - after_null:,} of {before_null:,} nulls")

    # 7. is_death
    df['is_death'] = df['disposal'].isin(['DEATH', 'FOUNDDEAD']).astype('Int8')
    df.loc[df['disposal'].isna(), 'is_death'] = pd.NA
    log(f"  is_death: {(df['is_death'] == 1).sum():,} deaths")

    # 8. is_medboard
    medboard_admission = df['admission'] == 'MED BD' if 'admission' in df.columns else pd.Series(False, index=df.index)
    medboard_type = df['admsn_type'].isin(['RECAT', 'RMB', 'IMB', 'RSMB']) if 'admsn_type' in df.columns else pd.Series(False, index=df.index)
    df['is_medboard'] = (medboard_admission | medboard_type).astype('Int8')
    log(f"  is_medboard: {(df['is_medboard'] == 1).sum():,} rows")

    # 9. is_newborn
    df['is_newborn'] = (df['nbb'] == 'Y').astype('Int8') if 'nbb' in df.columns else pd.NA
    if 'nbb' in df.columns:
        df.loc[df['nbb'].isna(), 'is_newborn'] = pd.NA
    log(f"  is_newborn: {(df['is_newborn'] == 1).sum():,} newborns")

    # 10. is_self
    df['is_self'] = (df['relation'] == 'SELF').astype('Int8') if 'relation' in df.columns else pd.NA
    if 'relation' in df.columns:
        df.loc[df['relation'].isna(), 'is_self'] = pd.NA
    log(f"  is_self: {(df['is_self'] == 1).sum():,} self")

    # 11. is_transfer_in
    if 'admsn_type' in df.columns:
        df['is_transfer_in'] = df['admsn_type'].isin(['TRANSFER', 'TRANSCIVIL']).astype('Int8')
    else:
        df['is_transfer_in'] = pd.NA
    log(f"  is_transfer_in: {(df['is_transfer_in'] == 1).sum():,} transfers")

    # 12. rank_tier
    if 'rank' in df.columns:
        df['rank_tier'] = df['rank'].map(RANK_TIER_MAP)
        df.loc[df['rank'].notna() & df['rank_tier'].isna(), 'rank_tier'] = 'OTHER'
        log(f"  rank_tier: {df['rank_tier'].notna().sum():,} classified")
    else:
        df['rank_tier'] = np.nan

    # 13. season
    month = df['admsn_date'].dt.month
    conditions = [
        month.between(4, 6),
        month.between(7, 9),
        month.between(10, 11),
        month.isin([12, 1, 2, 3]),
    ]
    choices = ['SUMMER', 'MONSOON', 'AUTUMN', 'WINTER']
    df['season'] = np.select(conditions, choices, default='')
    df.loc[df['admsn_date'].isna(), 'season'] = np.nan
    df.loc[df['season'] == '', 'season'] = np.nan
    log(f"  season: {df['season'].notna().sum():,} classified")

    # 14. admission_year
    df['admission_year'] = df['admsn_date'].dt.year.astype('Int64')
    log(f"  admission_year: {df['admission_year'].notna().sum():,} extracted")

    # 15. admission_month
    df['admission_month'] = df['admsn_date'].dt.month.astype('Int64')
    log(f"  admission_month: {df['admission_month'].notna().sum():,} extracted")

    # 16. patient_key
    if 'and_no' in df.columns and 'relationship' in df.columns:
        df['patient_key'] = (
            df['and_no'].astype(str).str.strip() + '_' +
            df['relationship'].astype(str).str.strip() + '_' +
            df['age_year'].astype(str).str.strip()
        )
        df.loc[df['and_no'].isna(), 'patient_key'] = np.nan
        log(f"  patient_key: {df['patient_key'].notna().sum():,} generated "
            f"({df['patient_key'].nunique():,} unique)")
    else:
        df['patient_key'] = np.nan

    # Data quality flag
    df['flag_age_suspect'] = 0
    if 'relation' in df.columns and 'rank' in df.columns:
        suspect = (df['age_year'] == 0) & (df['relation'] == 'SELF') & df['rank'].notna()
        df.loc[suspect, 'flag_age_suspect'] = 1
        if suspect.sum() > 0:
            log(f"  flag_age_suspect: {suspect.sum():,} rows")

    return df


# ═══════════════════════════════════════════════════════════════
# STEP 9: EXPORT TO CSV + PostgreSQL
# Key fix: deduplication uses a TEMP TABLE + row_id index, not a
# full-table GROUP BY scan — avoids the hang on large datasets.
# ═══════════════════════════════════════════════════════════════

def _copy_df_to_postgres(dataframe, table_name, cursor, connection):
    """
    Bulk-load a DataFrame into PostgreSQL using the COPY protocol.

    Deduplication strategy (admissions_v2 only):
    - Creates a temp table with a hash of all data columns
    - Deletes rows from the main table whose hashes appear in
      the temp table more than once — O(n) not O(n²)
    - This avoids the original GROUP BY all-columns scan that
      caused the pipeline to hang after final_audit.
    """
    cursor.execute(f"DROP TABLE IF EXISTS {table_name} CASCADE")
    connection.commit()

    # Build CREATE TABLE DDL from DataFrame dtypes
    col_defs = ["row_id SERIAL PRIMARY KEY"]
    for col in dataframe.columns:
        dtype = str(dataframe[col].dtype).lower()
        if 'int' in dtype:
            col_defs.append(f'"{col}" BIGINT')
        elif 'float' in dtype:
            col_defs.append(f'"{col}" DOUBLE PRECISION')
        elif 'datetime' in dtype:
            col_defs.append(f'"{col}" TIMESTAMP')
        elif 'bool' in dtype:
            col_defs.append(f'"{col}" BOOLEAN')
        else:
            col_defs.append(f'"{col}" TEXT')

    cursor.execute(f"CREATE TABLE {table_name} ({', '.join(col_defs)})")
    connection.commit()

    # Stream in 50k-row chunks via COPY
    chunk_size = 50_000
    total = len(dataframe)
    for start in range(0, total, chunk_size):
        end = min(start + chunk_size, total)
        chunk = dataframe.iloc[start:end]
        buffer = io.StringIO()
        chunk.to_csv(buffer, index=False, header=False, sep='\t', na_rep='\\N')
        buffer.seek(0)
        cols = ', '.join([f'"{c}"' for c in dataframe.columns])
        cursor.copy_expert(
            f"COPY {table_name} ({cols}) FROM STDIN "
            f"WITH (FORMAT csv, DELIMITER E'\\t', NULL '\\N')",
            buffer
        )
        connection.commit()
        log(f"    Pushed rows {start + 1:,}–{end:,} of {total:,}")

    # ── Fast hash-based deduplication (admissions_v2 only) ──────
    # Replaces the original GROUP BY all-cols scan which hung on
    # single-file ingestion due to a full table lock + seq scan.
    if table_name == 'admissions_v2':
        log("    Running hash-based deduplication (fast path)...")

        # Build a md5 expression over all data columns
        col_exprs = " || '|' || ".join(
            [f"COALESCE(CAST(\"{c}\" AS TEXT), '')" for c in dataframe.columns]
        )
        hash_expr = f"md5({col_exprs})"

        # Add a hash column to identify duplicates cheaply
        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN _row_hash TEXT")
        cursor.execute(f"UPDATE {table_name} SET _row_hash = {hash_expr}")
        cursor.execute(f"CREATE INDEX ON {table_name} (_row_hash)")
        connection.commit()

        # Delete all but the minimum row_id per hash
        cursor.execute(f"""
            DELETE FROM {table_name}
            WHERE row_id NOT IN (
                SELECT MIN(row_id)
                FROM {table_name}
                GROUP BY _row_hash
            )
        """)
        deleted = cursor.rowcount
        connection.commit()

        # Clean up the helper column
        cursor.execute(f"ALTER TABLE {table_name} DROP COLUMN _row_hash")
        connection.commit()

        if deleted > 0:
            log(f"    Dedup: removed {deleted:,} duplicate rows")
        else:
            log(f"    Dedup: no duplicates found")


def export(df):
    section("EXPORT")

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # CSV output
    csv_path = OUTPUT_DIR / "unified_admissions.csv"
    df.to_csv(csv_path, index=False)
    log(f"  CSV saved: {csv_path} ({os.path.getsize(csv_path) / 1024 / 1024:.1f} MB)")

    # PostgreSQL
    import psycopg2

    conn_str = os.getenv("POSTGRES_CONNECTION_HOSPITAL")
    if not conn_str:
        raise RuntimeError("POSTGRES_CONNECTION_HOSPITAL env var is not set")

    # NOTE: Do NOT log or print conn_str — it contains credentials
    pg_conn = psycopg2.connect(conn_str)
    pg_cur = pg_conn.cursor()

    # Table 1: admissions (main fact table)
    log(f"  Pushing {len(df):,} rows to admissions_v2...")
    _copy_df_to_postgres(df, 'admissions_v2', pg_cur, pg_conn)
    log("  admissions_v2 OK")

    # Table 2: hospital_lookup (dimension)
    hosp_cols = ['medical_unit', 'mil_hosp_id', 'mh', 'location', 'command', 'area_corps']
    existing_hosp_cols = [c for c in hosp_cols if c in df.columns]
    hospital = (
        df[existing_hosp_cols]
        .dropna(subset=['medical_unit'])
        .drop_duplicates(subset=['medical_unit'])
        .reset_index(drop=True)
    )
    # Cast to str before sort to avoid int vs str comparison error
    hospital['medical_unit'] = hospital['medical_unit'].astype(str)
    hospital = hospital.sort_values('medical_unit').reset_index(drop=True)
    if 'mil_hosp_id' in hospital.columns:
        hospital['mil_hosp_id'] = hospital['mil_hosp_id'].astype(str).replace('nan', '')
    _copy_df_to_postgres(hospital, 'hospital_lookup', pg_cur, pg_conn)
    log(f"  hospital_lookup: {len(hospital):,} hospitals")

    # Table 3: icd_lookup (dimension)
    icd_cols_present = [c for c in ['diagnosis_code1d', 'icd_no', 'diagnosis',
                                     'icd_chapter', 'icd_chapter_name'] if c in df.columns]
    if len(icd_cols_present) >= 2:
        icd = (
            df[icd_cols_present]
            .dropna(subset=['diagnosis_code1d'])
            .drop_duplicates(subset=['diagnosis_code1d'])
            .reset_index(drop=True)
        )
        icd['diagnosis_code1d'] = icd['diagnosis_code1d'].astype(str)
        icd = icd.sort_values('diagnosis_code1d').reset_index(drop=True)
        _copy_df_to_postgres(icd, 'icd_lookup', pg_cur, pg_conn)
        log(f"  icd_lookup: {len(icd):,} unique ICD codes")

    pg_cur.close()
    pg_conn.close()

    return csv_path, "PostgreSQL"


# ═══════════════════════════════════════════════════════════════
# STEP 10: FINAL AUDIT
# ═══════════════════════════════════════════════════════════════

def final_audit(df):
    section("FINAL AUDIT")

    log(f"  Total rows    : {len(df):,}")
    log(f"  Total columns : {len(df.columns)}")
    log(f"\n  Year breakdown:")
    df['data_year'] = pd.to_numeric(df['data_year'], errors='coerce').astype('Int64')
    for yr, cnt in df['data_year'].value_counts().sort_index().items():
        log(f"    {int(yr)}: {cnt:,} rows")

    log(f"\n  Column list ({len(df.columns)}):")
    for i, col in enumerate(sorted(df.columns)):
        null_pct = float(df[col].isna().mean()) * 100
        nunique = df[col].nunique()
        flag = "  ⚠ HIGH NULL" if null_pct > 50 else ""
        log(f"    {i+1:2d}. {col:<30} null={null_pct:5.1f}%  unique={nunique:>8,}{flag}")

    for col, _ in [('category', 10), ('command', 8), ('sex', 4), ('relation', 4)]:
        if col in df.columns:
            unique_vals = df[col].dropna().unique()
            log(f"\n  {col} unique values ({len(unique_vals)}): {sorted(unique_vals)[:20]}")


# ═══════════════════════════════════════════════════════════════
# SHARED PIPELINE CORE (used by both main() and run_pipeline_for_files())
# ═══════════════════════════════════════════════════════════════

def _run_pipeline(dfs: dict):
    """
    Accepts a dict of {year: DataFrame}, runs all cleaning steps,
    returns the unified cleaned DataFrame.
    """
    section("MERGING ALL YEARS")
    all_cols: set = set()
    for df in dfs.values():
        all_cols.update(df.columns)
    log(f"  Union of all columns: {len(all_cols)}")

    for year, df in dfs.items():
        missing = all_cols - set(df.columns)
        for col in missing:
            df[col] = np.nan
        if missing:
            log(f"  [{year}] Added {len(missing)} NULL columns for missing fields")

    unified = pd.concat(dfs.values(), ignore_index=True)

    before_count = len(unified)
    unified.drop_duplicates(inplace=True)
    after_count = len(unified)
    if before_count > after_count:
        log(f"  Removed {before_count - after_count:,} duplicate rows")

    log(f"  Merged shape: {len(unified):,} rows × {len(unified.columns)} cols")

    for leak_col in ['diagnosis_final']:
        if leak_col in unified.columns:
            unified.drop(columns=[leak_col], inplace=True)
            log(f"  Dropped leaked column: {leak_col}")

    unified = standardise_values(unified)
    unified = sanitise_dates(unified)
    unified = compute_los(unified)
    unified = fix_nbb_weight(unified)
    unified = fix_ages(unified)
    unified = normalise_stations(unified)
    unified = recover_hospital_metadata(unified)
    unified = engineer_features(unified)
    final_audit(unified)   # audit BEFORE export — no hang risk here

    return unified


# ═══════════════════════════════════════════════════════════════
# PUBLIC API ENTRY POINT
# Called by FastAPI router for uploaded files
# ═══════════════════════════════════════════════════════════════

def run_pipeline_for_files(file_paths):
    """
    Process a list of uploaded Excel file paths and push to PostgreSQL.

    Year is inferred from the filename (e.g. DASHBD23.xlsx → 2023).
    Falls back to 2024 if no year pattern is found.
    """
    # Reset audit log for this run so API responses stay clean
    global AUDIT
    AUDIT = []

    log("=" * 70)
    log("  API INGEST PIPELINE INITIATED")
    log(f"  Run at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log("=" * 70)

    dfs = {}
    for path in file_paths:
        p = Path(path)
        m = _re.search(r'(20)?(21|22|23|24)', p.name)
        year = int("20" + m.group(2)) if m else 2024
        log(f"  Processing {p.name} as year {year}")
        dfs[year] = load_year(year, p)

    if not dfs:
        raise ValueError("No valid files to process")

    unified = _run_pipeline(dfs)

    # Export (CSV + PostgreSQL)
    csv_path, db_label = export(unified)

    log(f"\n{'='*70}")
    log("  API PIPELINE COMPLETE")
    log(f"{'='*70}")

    return {
        "status": "success",
        "rows_processed": len(unified),
        "csv_path": str(csv_path),
        "audit_logs": AUDIT[-200:],   # last 200 lines for the API response
    }
