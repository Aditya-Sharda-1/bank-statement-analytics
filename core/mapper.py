from dataclasses import dataclass, field

import re
import unicodedata

import pandas as pd

from core.extractor import (
    ExtractionResult,
    normalize_column_name,
    COLUMN_ALIASES,
    CURRENCY_CODES,
)


# ==================================================
# EXCEPTIONS
# ==================================================


class MappingError(Exception):
    """Raised when financial columns cannot be safely mapped."""


# ==================================================
# STANDARD SCHEMA
# ==================================================


STANDARD_FIELDS = (
    "transaction_date",
    "value_date",
    "description",
    "reference_number",
    "debit",
    "credit",
    "amount",
    "transaction_type",
    "balance",
    "currency",
)


FINANCIAL_FIELDS = (
    "debit",
    "credit",
    "amount",
    "balance",
)


# ==================================================
# COLUMN ALIASES
# ==================================================


# Shared COLUMN_ALIASES imported from extractor.


# ==================================================
# CURRENCY IDENTIFICATION
# ==================================================


# Shared CURRENCY_CODES imported from extractor.


CURRENCY_SYMBOLS = {
    "₹": "INR",
    "€": "EUR",
    "£": "GBP",
}


# ==================================================
# RESULT CONTRACT
# ==================================================


@dataclass
class MappingResult:
    """Mapped financial data and mapping metadata."""

    dataframe: pd.DataFrame = field(repr=False)

    mapping: dict[str, str] = field(repr=False)

    amount_format: str

    currency: str | None = None

    currency_by_field: dict[str, str] = field(
        default_factory=dict,
        repr=False,
    )

    unmapped_columns: list[str] = field(
        default_factory=list,
        repr=False,
    )

    unmapped_dataframe: pd.DataFrame = field(
        default_factory=pd.DataFrame,
        repr=False,
    )

    missing_optional_fields: list[str] = field(
        default_factory=list,
    )

    source_records: list[int] = field(
        default_factory=list,
        repr=False,
    )

    warnings: list[str] = field(
        default_factory=list,
        repr=False,
    )

    manual_fields: list[str] = field(
        default_factory=list,
    )

    has_extraction_data_loss: bool = False


# ==================================================
# SOURCE COLUMN METADATA
# ==================================================


def recover_original_columns(
    extraction: ExtractionResult,
) -> dict[str, str]:
    """
    Recover the relationship between extracted columns
    and original source labels.

    Replay the extractor's column preparation logic
    using the retained dataframe values.
    """

    source_columns = list(
        extraction.dataframe.columns
    )

    original_columns = extraction.original_columns

    normalized_originals = [
        normalize_column_name(column)
        for column in original_columns
    ]

    reserved_names = {
        column
        for column in normalized_originals
        if column
    }

    reconstructed_columns = []

    original_labels = {}

    for index, normalized in enumerate(
        normalized_originals
    ):

        if normalized:

            candidate = normalized

        else:

            base_name = f"unnamed_{index + 1}"

            candidate = base_name

            suffix = 2

            while (
                normalize_column_name(candidate)
                in reserved_names
            ):

                candidate = f"{base_name}_{suffix}"

                suffix += 1

            if candidate not in source_columns:

                continue

            reserved_names.add(
                normalize_column_name(candidate)
            )

        reconstructed_columns.append(candidate)

        original_labels[candidate] = (
            original_columns[index]
        )

    if reconstructed_columns != source_columns:

        raise MappingError(
            "Unable to establish reliable source column metadata."
        )

    return original_labels


# ==================================================
# MANUAL MAPPING VALIDATION
# ==================================================


def validate_manual_mapping(
    manual_mapping: dict[str, str | None] | None,
    source_columns: list[str],
) -> dict[str, str | None]:

    if manual_mapping is None:

        return {}

    if not isinstance(manual_mapping, dict):

        raise MappingError(
            "Manual mapping must be a dictionary."
        )

    validated = {}

    assigned_sources = set()

    for target, source in manual_mapping.items():

        if target not in STANDARD_FIELDS:

            raise MappingError(
                "Manual mapping contains an unsupported target field."
            )

        if source is None:

            validated[target] = None

            continue

        if not isinstance(source, str):

            raise MappingError(
                "Manual mapping source must be a column name."
            )

        if source not in source_columns:

            raise MappingError(
                "A manually selected source column does not exist."
            )

        if source in assigned_sources:

            raise MappingError(
                "A source column cannot be assigned to multiple fields."
            )

        assigned_sources.add(source)

        validated[target] = source

    return validated


# ==================================================
# AUTOMATIC COLUMN IDENTIFICATION
# ==================================================


def detect_column_candidates(
    source_columns: list[str],
    original_labels: dict[str, str],
) -> dict[str, list[str]]:

    candidates = {
        field_name: []
        for field_name in STANDARD_FIELDS
    }

    for source in source_columns:

        normalized_labels = {
            normalize_column_name(source),
            normalize_column_name(
                original_labels[source]
            ),
        }

        # Remove recognized currency codes for role detection.
        cleaned_labels = set()

        for label in normalized_labels:

            words = label.split()

            words = [
                word
                for word in words
                if word.upper() not in CURRENCY_CODES
            ]

            cleaned_labels.add(
                " ".join(words)
            )

        normalized_labels.update(cleaned_labels)
        # Symbol-bearing suffixes may identify a role without identifying currency.
        label = original_labels[source]
        suffix = re.search(r"\(([^()]*)\)\s*$", label)
        if suffix and any(unicodedata.category(c) == "Sc" for c in suffix.group(1)):
            normalized_labels.add(normalize_column_name(label[:suffix.start()]))

        for target, aliases in COLUMN_ALIASES.items():

            if normalized_labels.intersection(aliases):

                candidates[target].append(source)

    return candidates


# ==================================================
# MAPPING RESOLUTION
# ==================================================


def resolve_mapping(
    candidates: dict[str, list[str]],
    manual_mapping: dict[str, str | None],
) -> dict[str, str]:

    mapping = {
        target: source
        for target, source in manual_mapping.items()
        if source is not None
    }

    used_sources = set(mapping.values())

    for target in STANDARD_FIELDS:

        if target in manual_mapping:

            continue

        available = [
            source
            for source in candidates[target]
            if source not in used_sources
        ]

        if len(available) > 1:

            raise MappingError(
                f"Ambiguous mapping for {target}. "
                "Manual selection is required."
            )

        if len(available) == 1:

            source = available[0]

            mapping[target] = source

            used_sources.add(source)

    return mapping


# ==================================================
# REQUIRED FIELD VALIDATION
# ==================================================


def validate_unmapped_financial_columns(mapping, manual, original_labels):
    """Require explicit resolution of financial headers with unknown qualifiers."""
    for position, (source, label) in enumerate(original_labels.items(), 1):
        if source in mapping.values():
            continue
        base = re.sub(r"\s*\([^()]*\)\s*$|\s*\[[^\[\]]*\]\s*$", "", label)
        if base == label:
            base = re.sub(r"\s+[A-Za-z]{3}\s*$", "", label)
        if base == label:
            continue
        for target in FINANCIAL_FIELDS:
            if normalize_column_name(base) in COLUMN_ALIASES[target] and target not in manual:
                raise MappingError(
                    f"Unresolved financial qualifier for {target} at column {position}. "
                    "Manual mapping is required."
                )


def identify_amount_format(
    mapping: dict[str, str],
) -> str:

    if "transaction_date" not in mapping:

        raise MappingError(
            "A transaction date column is required."
        )

    has_debit = "debit" in mapping

    has_credit = "credit" in mapping

    has_amount = "amount" in mapping

    has_type = "transaction_type" in mapping

    if has_amount and (has_debit or has_credit):

        raise MappingError(
            "Conflicting transaction amount representations. "
            "Manual mapping is required."
        )

    if has_debit or has_credit:

        return "separate"

    if has_amount and has_type:

        return "combined"

    if has_amount:

        return "amount_only"

    raise MappingError(
        "No usable transaction amount columns were identified."
    )


# ==================================================
# CURRENCY METADATA
# ==================================================


def detect_header_currencies(
    label: str,
) -> set[str]:

    label = unicodedata.normalize(
        "NFKC",
        label,
    )

    detected = set()

    tokens = re.findall(
        r"[A-Za-z]+",
        label.upper(),
    )

    for token in tokens:

        if token in CURRENCY_CODES:

            detected.add(token)

    for symbol, currency in CURRENCY_SYMBOLS.items():

        if symbol in label:

            detected.add(currency)

    if re.search(
        r"\bRS\.?(?![A-Za-z])",
        label,
        flags=re.IGNORECASE,
    ):

        detected.add("INR")

    return detected


def identify_currency_metadata(
    mapping: dict[str, str],
    original_labels: dict[str, str],
) -> tuple[str | None, dict[str, str]]:

    currency_by_field = {}

    detected_currencies = set()

    for target in FINANCIAL_FIELDS:

        if target not in mapping:

            continue

        source = mapping[target]

        original_label = original_labels[source]

        currencies = detect_header_currencies(
            original_label
        )

        if len(currencies) > 1:

            raise MappingError(
                f"Conflicting currency indicators for {target}."
            )

        if len(currencies) == 1:

            currency = next(iter(currencies))

            currency_by_field[target] = currency

            detected_currencies.add(currency)

    if len(detected_currencies) > 1:

        raise MappingError(
            "Multiple currencies were detected in financial columns. "
            "Currency reconciliation is required."
        )

    currency = (
        next(iter(detected_currencies))
        if detected_currencies
        else None
    )

    return currency, currency_by_field


# ==================================================
# MAIN MAPPING FUNCTION
# ==================================================


def map_columns(
    extraction: ExtractionResult,
    manual_mapping: dict[str, str | None] | None = None,
) -> MappingResult:
    """
    Map extracted financial columns into a standard schema.

    Raw financial values remain unchanged.
    """

    if not isinstance(extraction, ExtractionResult):

        raise MappingError(
            "An ExtractionResult instance is required."
        )

    source_dataframe = extraction.dataframe

    if not isinstance(source_dataframe, pd.DataFrame):
        raise MappingError("Source dataframe is invalid.")

    source_columns = list(
        source_dataframe.columns
    )

    if not source_dataframe.columns.is_unique:

        raise MappingError(
            "Source dataframe contains duplicate columns."
        )

    if (len(extraction.source_records) != len(source_dataframe)
        or any(type(n) is not int or n <= 0 for n in extraction.source_records)
        or len(set(extraction.source_records)) != len(source_dataframe)) :

        raise MappingError(
            "Source record metadata does not match dataframe rows."
        )

    # ----------------------------------------------
    # 1. Recover original source labels
    # ----------------------------------------------

    original_labels = recover_original_columns(
        extraction
    )

    # ----------------------------------------------
    # 2. Validate manual configuration
    # ----------------------------------------------

    manual = validate_manual_mapping(
        manual_mapping,
        source_columns,
    )

    # ----------------------------------------------
    # 3. Identify and resolve column candidates
    # ----------------------------------------------

    candidates = detect_column_candidates(
        source_columns,
        original_labels,
    )

    mapping = resolve_mapping(
        candidates,
        manual,
    )

    # ----------------------------------------------
    # 4. Identify financial representation
    # ----------------------------------------------

    validate_unmapped_financial_columns(mapping, manual, original_labels)

    amount_format = identify_amount_format(
        mapping
    )

    # ----------------------------------------------
    # 5. Identify header currency metadata
    # ----------------------------------------------

    currency, currency_by_field = (
        identify_currency_metadata(
            mapping,
            original_labels,
        )
    )

    unresolved_currency_fields = []
    for target in FINANCIAL_FIELDS:
        if target not in mapping:
            continue
        label = original_labels[mapping[target]]
        # Any unresolved symbol or qualifier is evidence requiring verification.
        unknown_symbol = any(unicodedata.category(c) == "Sc" and c not in CURRENCY_SYMBOLS for c in label)
        unknown_qualifier = target not in currency_by_field and normalize_column_name(label) not in COLUMN_ALIASES[target]
        if unknown_symbol or unknown_qualifier:
            unresolved_currency_fields.append(target)
    if unresolved_currency_fields:
        currency = None

    # ----------------------------------------------
    # 6. Construct standardized dataframe
    # ----------------------------------------------

    mapped_dataframe = pd.DataFrame(
        index=source_dataframe.index
    )

    for target in STANDARD_FIELDS:

        if target in mapping:

            mapped_dataframe[target] = (
                source_dataframe[
                    mapping[target]
                ].copy()
            )

    # ----------------------------------------------
    # 7. Preserve unmapped columns
    # ----------------------------------------------

    mapped_sources = set(
        mapping.values()
    )

    unmapped_columns = [
        source
        for source in source_columns
        if source not in mapped_sources
    ]

    unmapped_dataframe = (
        source_dataframe[
            unmapped_columns
        ].copy()
    )

    record_index = pd.Index(extraction.source_records, name="source_record", dtype="int64")
    mapped_dataframe.index = record_index
    unmapped_dataframe.index = record_index.copy()

    # ----------------------------------------------
    # 8. Identify missing optional fields
    # ----------------------------------------------

    missing_optional_fields = [
        target
        for target in STANDARD_FIELDS
        if target != "transaction_date"
        and target not in mapping
    ]

    # ----------------------------------------------
    # 9. Generate warnings
    # ----------------------------------------------

    warnings = list(
        extraction.warnings
    )

    for target in unresolved_currency_fields:
        warnings.append(f"Unresolved currency indicator for {target}; verify before analysis.")

    if "transaction_type" in mapping:
        warnings.append(
            "Verify transaction_type semantics before interpreting direction; "
            "the field may describe a channel or qualify the balance."
        )

    if extraction.has_data_loss:

        warnings.append(
            "Extraction contains rejected records. "
            "Review them before financial analysis."
        )

    if unmapped_columns:

        warnings.append(
            f"{len(unmapped_columns)} source column(s) "
            "remain unmapped and have been preserved."
        )

    if "description" not in mapping:

        warnings.append(
            "Description column is unavailable. "
            "Transaction classification may be limited."
        )

    if "balance" not in mapping:

        warnings.append(
            "Balance column is unavailable. "
            "Balance analytics may be limited."
        )

    if amount_format == "separate":

        if "debit" not in mapping:

            warnings.append(
                "Debit column is unavailable."
            )

        if "credit" not in mapping:

            warnings.append(
                "Credit column is unavailable."
            )

    if amount_format == "amount_only":

        warnings.append(
            "Amount direction convention must be established "
            "before financial analysis."
        )

    if currency is None:

        warnings.append(
            "Statement currency could not be established "
            "from financial column headers."
        )

    if "currency" in mapping:

        warnings.append(
            "Transaction-level currency values require "
            "downstream validation."
        )

    # ----------------------------------------------
    # 10. Return mapping result
    # ----------------------------------------------

    return MappingResult(
        dataframe=mapped_dataframe,
        mapping=mapping,
        amount_format=amount_format,
        currency=currency,
        currency_by_field=currency_by_field,
        unmapped_columns=unmapped_columns,
        unmapped_dataframe=unmapped_dataframe,
        missing_optional_fields=missing_optional_fields,
        source_records=list(
            extraction.source_records
        ),
        warnings=warnings,
        manual_fields=list(manual),
        has_extraction_data_loss=(
            extraction.has_data_loss
        ),
    )
