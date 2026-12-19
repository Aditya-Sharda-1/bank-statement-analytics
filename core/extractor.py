import csv
import io
import re
import unicodedata

from dataclasses import dataclass, field
from itertools import islice

import pandas as pd


# ==================================================
# CONFIGURATION
# ==================================================

SUPPORTED_DELIMITERS = (",", ";", "\t", "|")

DEFAULT_MAX_SCAN_ROWS = 100

DEFAULT_MAX_FILE_SIZE = 25 * 1024 * 1024


# ==================================================
# EXCEPTIONS AND RESULT CONTRACT
# ==================================================


class ExtractionError(Exception):
    """Raised when a CSV file cannot be reliably extracted."""


@dataclass
class ExtractionResult:
    """Raw extraction output and source record metadata."""

    dataframe: pd.DataFrame = field(repr=False)

    encoding: str

    delimiter: str

    header_row: int

    original_columns: list[str] = field(repr=False)

    warnings: list[str] = field(
        default_factory=list,
        repr=False,
    )

    rejected_records: list[tuple[int, list[str]]] = field(
        default_factory=list,
        repr=False,
    )

    source_records: list[int] = field(
        default_factory=list,
        repr=False,
    )

    preamble_records: list[tuple[int, list[str]]] = field(
        default_factory=list,
        repr=False,
    )

    repeated_header_records: list[int] = field(
        default_factory=list,
        repr=False,
    )

    ignored_blank_records: list[int] = field(
        default_factory=list,
        repr=False,
    )

    @property
    def has_data_loss(self) -> bool:
        """Indicate potential data missing from the dataframe."""

        return bool(self.rejected_records)


# ==================================================
# HEADER ALIASES
# ==================================================

COLUMN_ALIASES = {'transaction_date': {'booking date',
                      'date',
                      'posting date',
                      'tran date',
                      'trans date',
                      'transaction date',
                      'transaction dt',
                      'txn date',
                      'txn dt'},
 'value_date': {'effective date', 'value dt', 'settlement date', 'value date'},
 'description': {'description',
                 'description narration',
                 'details',
                 'memo',
                 'narration',
                 'particulars',
                 'payment details',
                 'remarks',
                 'transaction description',
                 'transaction details'},
 'reference_number': {'cheque no',
                      'cheque number',
                      'cheque reference no',
                      'cheque reference number',
                      'chq no',
                      'chq ref no',
                      'ref no',
                      'ref number',
                      'reference no',
                      'reference number',
                      'transaction id',
                      'transaction reference',
                      'transaction reference number',
                      'utr',
                      'utr number'},
 'debit': {'amount debited',
           'debit',
           'debit amount',
           'debit amt',
           'dr',
           'dr amount',
           'dr amt',
           'money out',
           'paid out',
           'withdrawal',
           'withdrawal amount',
           'withdrawal amt',
           'withdrawals'},
 'credit': {'amount credited',
            'cr',
            'cr amount',
            'cr amt',
            'credit',
            'credit amount',
            'credit amt',
            'deposit',
            'deposit amount',
            'deposit amt',
            'deposits',
            'money in',
            'paid in'},
 'amount': {'amount', 'transaction amount', 'txn amount', 'net amount'},
 'transaction_type': {'cr dr',
                      'credit debit',
                      'credit debit indicator',
                      'debit credit',
                      'debit credit indicator',
                      'dr cr',
                      'transaction direction',
                      'transaction type',
                      'txn type',
                      'type'},
 'balance': {'account balance',
             'available balance',
             'balance',
             'balance amount',
             'closing balance',
             'ledger balance',
             'running balance'},
 'currency': {'ccy',
              'currency',
              'currency code',
              'currency type',
              'transaction currency'}}

CURRENCY_CODES = {
    "INR",
    "USD",
    "EUR",
    "GBP",
    "JPY",
    "AUD",
    "CAD",
    "CHF",
    "SGD",
    "AED",
    "HKD",
    "CNY",
    "NZD",
    "SAR",
    "QAR",
    "KWD",
    "BHD",
    "OMR",
    "ZAR",
    "THB",
    "MYR",
}

CURRENCY_PATTERN = re.compile(r"\b(?:" + "|".join(sorted(code.lower() for code in CURRENCY_CODES | {"RS"})) + r")\b")

HEADER_ALIASES = {
    "date": COLUMN_ALIASES["transaction_date"] | COLUMN_ALIASES["value_date"],
    **{key: COLUMN_ALIASES[key] for key in ("debit", "credit", "balance", "description", "amount")},
    "type": COLUMN_ALIASES["transaction_type"],
}


SAFE_COLUMN_LABELS = frozenset(
    alias
    for aliases in HEADER_ALIASES.values()
    for alias in aliases
)


# ==================================================
# CONFIGURATION VALIDATION
# ==================================================


def validate_structure_configuration(
    delimiter: str | None,
    header_row: int | None,
    max_scan_rows: int,
) -> None:
    """Validate CSV structure configuration."""

    if (
        type(max_scan_rows) is not int
        or max_scan_rows <= 0
    ):
        raise ExtractionError(
            "Header scan limit must be a positive integer."
        )

    if delimiter is not None:

        if (
            not isinstance(delimiter, str)
            or delimiter not in SUPPORTED_DELIMITERS
        ):
            raise ExtractionError(
                "Unsupported delimiter."
            )

    if header_row is not None:

        if (
            type(header_row) is not int
            or header_row < 0
        ):
            raise ExtractionError(
                "Header row must be a non-negative integer."
            )


def validate_configuration(
    file_bytes: bytes,
    delimiter: str | None,
    header_row: int | None,
    max_scan_rows: int,
    max_file_size: int,
) -> None:
    """Validate extraction inputs before processing."""

    if not isinstance(file_bytes, bytes):

        raise ExtractionError(
            "The uploaded file must contain bytes."
        )

    if (
        type(max_file_size) is not int
        or max_file_size <= 0
    ):
        raise ExtractionError(
            "Maximum file size must be a positive integer."
        )

    validate_structure_configuration(
        delimiter=delimiter,
        header_row=header_row,
        max_scan_rows=max_scan_rows,
    )

    if len(file_bytes) > max_file_size:

        raise ExtractionError(
            "The uploaded file exceeds the allowed size limit."
        )


# ==================================================
# ENCODING DETECTION
# ==================================================


def decode_file(file_bytes: bytes) -> tuple[str, str]:
    """Decode CSV bytes using supported encodings."""

    if not file_bytes:

        raise ExtractionError(
            "The uploaded file is empty."
        )

    if file_bytes.startswith(
        (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")
    ):

        encodings = ["utf-32"]

    elif file_bytes.startswith(
        (b"\xff\xfe", b"\xfe\xff")
    ):

        encodings = ["utf-16"]

    elif b"\x00" in file_bytes:

        sample = file_bytes[:4096]

        even_bytes = sample[::2]

        odd_bytes = sample[1::2]

        even_null_ratio = (
            even_bytes.count(0)
            / max(len(even_bytes), 1)
        )

        odd_null_ratio = (
            odd_bytes.count(0)
            / max(len(odd_bytes), 1)
        )

        if (
            odd_null_ratio > 0.3
            and even_null_ratio < 0.1
        ):

            encodings = ["utf-16-le"]

        elif (
            even_null_ratio > 0.3
            and odd_null_ratio < 0.1
        ):

            encodings = ["utf-16-be"]

        else:

            raise ExtractionError(
                "Unsupported encoding or unexpected null bytes."
            )

    else:

        encodings = ["utf-8-sig", "cp1252"]

    for encoding in encodings:

        try:

            text = file_bytes.decode(encoding)

            if "\x00" in text:

                continue

            if not text.strip():

                raise ExtractionError(
                    "The uploaded file contains no readable data."
                )

            return text, encoding

        except UnicodeDecodeError:

            continue

    raise ExtractionError(
        "Unable to decode the file using supported encodings."
    )


# ==================================================
# COLUMN NORMALIZATION
# ==================================================


def normalize_column_name(name: str) -> str:
    """Normalize column labels for financial role identification."""

    name = unicodedata.normalize(
        "NFKC",
        str(name),
    )

    name = name.strip().lower()

    name = re.sub(
        r"[^a-z0-9\s]",
        " ",
        name,
    )

    name = re.sub(
        CURRENCY_PATTERN,
        "",
        name,
    )

    name = re.sub(
        r"\s+",
        " ",
        name,
    )

    return name.strip()


# ==================================================
# HEADER IDENTITY
# ==================================================


def header_signature(row: list[str]) -> tuple[str, ...]:
    """
    Identify structurally identical headers.

    Unlike column normalization, this preserves currency
    indicators, punctuation, column order and empty fields.
    """

    return tuple(
        unicodedata.normalize(
            "NFC",
            value,
        ).strip().casefold()
        for value in row
    )


# ==================================================
# HEADER SCORING
# ==================================================


def score_header(row: list[str]) -> int:
    """Score a record using recognized financial column labels."""

    if len(row) < 2:

        return 0

    normalized = {
        normalize_column_name(value)
        for value in row
    }

    matched_groups = {
        group
        for group, aliases in HEADER_ALIASES.items()
        if normalized.intersection(aliases)
    }

    has_date = "date" in matched_groups

    has_financial_column = bool(
        matched_groups.intersection(
            {"debit", "credit", "amount", "balance"}
        )
    )

    if not has_date or not has_financial_column:

        return 0

    return len(matched_groups)


# ==================================================
# CSV PARSING
# ==================================================


def parse_records(
    text: str,
    delimiter: str,
) -> list[list[str]]:
    """Parse logical CSV records using strict validation."""

    reader = csv.reader(
        io.StringIO(text, newline=""),
        delimiter=delimiter,
        strict=True,
    )

    try:

        return list(reader)

    except csv.Error:

        raise ExtractionError(
            "Malformed CSV structure near "
            f"physical line {reader.line_num}."
        ) from None


# ==================================================
# STRUCTURE DETECTION
# ==================================================


def detect_structure(
    text: str,
    max_scan_rows: int = DEFAULT_MAX_SCAN_ROWS,
    delimiter: str | None = None,
    header_row: int | None = None,
) -> tuple[str, int]:
    """Detect a supported delimiter and transaction header."""

    validate_structure_configuration(
        delimiter=delimiter,
        header_row=header_row,
        max_scan_rows=max_scan_rows,
    )

    if delimiter is not None:

        delimiters = (delimiter,)

    else:

        delimiters = SUPPORTED_DELIMITERS

    candidates = []

    for current_delimiter in delimiters:

        reader = csv.reader(
            io.StringIO(text, newline=""),
            delimiter=current_delimiter,
            strict=True,
        )

        try:

            # Manual header selection.
            if header_row is not None:

                selected_row = next(
                    islice(
                        reader,
                        header_row,
                        header_row + 1,
                    ),
                    None,
                )

                if (
                    selected_row is not None
                    and len(selected_row) >= 2
                ):

                    candidates.append(
                        (
                            score_header(selected_row),
                            current_delimiter,
                            header_row,
                            header_signature(selected_row),
                        )
                    )

                continue

            # Automatic header selection.
            for index, row in enumerate(
                islice(reader, max_scan_rows)
            ):

                score = score_header(row)

                if score >= 2:

                    candidates.append(
                        (
                            score,
                            current_delimiter,
                            index,
                            header_signature(row),
                        )
                    )

        except csv.Error:

            # Another delimiter may still be valid.
            # The selected structure is parsed strictly later.
            continue

    if not candidates:

        if header_row is not None:

            raise ExtractionError(
                "Invalid manual header selection."
            )

        raise ExtractionError(
            "Could not identify a transaction header."
        )

    best_score = max(
        candidate[0]
        for candidate in candidates
    )

    best_matches = [
        candidate
        for candidate in candidates
        if candidate[0] == best_score
    ]

    unique_matches = {}

    for candidate in best_matches:

        _, current_delimiter, _, signature = candidate

        key = (
            current_delimiter,
            signature,
        )

        if key not in unique_matches:

            unique_matches[key] = candidate

    if len(unique_matches) > 1:

        raise ExtractionError(
            "Multiple possible headers were detected. "
            "Manual selection or separate statements "
            "may be required."
        )

    selected = next(
        iter(unique_matches.values())
    )

    _, selected_delimiter, selected_header, _ = selected

    return selected_delimiter, selected_header


# ==================================================
# CONFLICTING HEADER PROTECTION
# ==================================================


def validate_header_consistency(
    rows: list[list[str]],
    selected_header: int,
) -> None:
    """
    Reject recognizable conflicting transaction headers.

    Inspect records before and after the selected header,
    including records outside the initial scan window.
    """

    selected_signature = header_signature(
        rows[selected_header]
    )

    for index, row in enumerate(rows):

        if index == selected_header:

            continue

        if len(row) < 2:

            continue

        current_signature = header_signature(row)

        if current_signature == selected_signature:

            if index < selected_header:

                raise ExtractionError(
                    "An earlier matching transaction header "
                    f"was found at record {index + 1}. "
                    "Select the earliest transaction header."
                )

            continue

        if score_header(row) >= 2:

            raise ExtractionError(
                "Conflicting transaction header detected "
                f"at record {index + 1}. "
                "Separate transaction sections before extraction."
            )


# ==================================================
# SAFE DUPLICATE COLUMN ERRORS
# ==================================================


def validate_duplicate_columns(
    normalized_columns: list[str],
) -> None:
    """Reject duplicate labels without exposing arbitrary names."""

    seen = {}

    for index, column in enumerate(
        normalized_columns,
        start=1,
    ):

        if not column:

            continue

        if column in seen:

            first_position = seen[column]

            safe_label = ""

            if column in SAFE_COLUMN_LABELS:

                safe_label = f" ({column})"

            raise ExtractionError(
                "Duplicate normalized column names"
                f"{safe_label} detected at positions "
                f"{first_position} and {index}."
            )

        seen[column] = index


# ==================================================
# UNIQUE PLACEHOLDER GENERATION
# ==================================================


def generate_unnamed_column(
    position: int,
    reserved_names: set[str],
) -> str:
    """Generate a unique placeholder for an unnamed column."""

    base_name = f"unnamed_{position}"

    candidate = base_name

    suffix = 2

    while (
        normalize_column_name(candidate)
        in reserved_names
    ):

        candidate = f"{base_name}_{suffix}"

        suffix += 1

    reserved_names.add(
        normalize_column_name(candidate)
    )

    return candidate


# ==================================================
# COLUMN PREPARATION
# ==================================================


def prepare_columns(
    original_columns: list[str],
    valid_rows: list[list[str]],
    warnings: list[str],
    has_rejected_records: bool = False,
) -> tuple[list[str], list[list[str]]]:
    """Normalize columns while conservatively preserving data."""

    normalized_columns = [
        normalize_column_name(column)
        for column in original_columns
    ]

    validate_duplicate_columns(
        normalized_columns
    )

    reserved_names = {
        column
        for column in normalized_columns
        if column
    }

    keep_indices = []

    for index, column in enumerate(
        normalized_columns
    ):

        if column:

            keep_indices.append(index)

            continue

        contains_data = any(
            row[index].strip()
            for row in valid_rows
        )

        is_trailing = all(
            not remaining
            for remaining in normalized_columns[index:]
        )

        is_originally_unnamed = not (
            original_columns[index].strip()
        )

        if (
            is_originally_unnamed
            and is_trailing
            and not contains_data
            and not has_rejected_records
        ):

            warnings.append(
                f"Removed empty trailing column {index + 1}."
            )

            continue

        generated_name = generate_unnamed_column(
            position=index + 1,
            reserved_names=reserved_names,
        )

        normalized_columns[index] = generated_name

        keep_indices.append(index)

        warnings.append(
            f"Unnamed or unrecognized column {index + 1} "
            f"was preserved as {generated_name}."
        )

    final_columns = [
        normalized_columns[index]
        for index in keep_indices
    ]

    if not final_columns:

        raise ExtractionError(
            "No usable columns were found."
        )

    # Avoid copying all accepted rows when no columns
    # were removed.
    if len(keep_indices) == len(original_columns):

        return final_columns, valid_rows

    final_rows = [
        [
            row[index]
            for index in keep_indices
        ]
        for row in valid_rows
    ]

    return final_columns, final_rows


# ==================================================
# MAIN EXTRACTION FUNCTION
# ==================================================


def extract_csv(
    file_bytes: bytes,
    delimiter: str | None = None,
    header_row: int | None = None,
    max_scan_rows: int = DEFAULT_MAX_SCAN_ROWS,
    max_file_size: int = DEFAULT_MAX_FILE_SIZE,
) -> ExtractionResult:
    """
    Extract raw CSV statement data with source traceability.

    Header row indices are zero-based.

    Source, rejected, preamble, repeated-header and ignored
    blank record numbers are one-based logical CSV records.

    Financial values remain unparsed strings.

    Rejected records indicate potential missing data in
    the returned dataframe.
    """

    # ----------------------------------------------
    # 1. Validate configuration
    # ----------------------------------------------

    validate_configuration(
        file_bytes=file_bytes,
        delimiter=delimiter,
        header_row=header_row,
        max_scan_rows=max_scan_rows,
        max_file_size=max_file_size,
    )

    manual_header_selected = header_row is not None

    # ----------------------------------------------
    # 2. Decode file
    # ----------------------------------------------

    text, encoding = decode_file(
        file_bytes
    )

    # ----------------------------------------------
    # 3. Detect CSV structure
    # ----------------------------------------------

    delimiter, header_row = detect_structure(
        text,
        max_scan_rows=max_scan_rows,
        delimiter=delimiter,
        header_row=header_row,
    )

    # ----------------------------------------------
    # 4. Parse CSV records
    # ----------------------------------------------

    rows = parse_records(
        text,
        delimiter,
    )

    if header_row >= len(rows):

        raise ExtractionError(
            "Selected header row is outside the file."
        )

    # ----------------------------------------------
    # 5. Verify header consistency
    # ----------------------------------------------

    validate_header_consistency(
        rows=rows,
        selected_header=header_row,
    )

    original_columns = [
        column.strip()
        for column in rows[header_row]
    ]

    expected_width = len(
        original_columns
    )

    original_signature = header_signature(
        rows[header_row]
    )

    # ----------------------------------------------
    # 6. Initialize extraction metadata
    # ----------------------------------------------

    valid_rows = []

    rejected_records = []

    source_records = []

    preamble_records = []

    repeated_header_records = []

    ignored_blank_records = []

    warnings = []

    # ----------------------------------------------
    # 7. Encoding warnings
    # ----------------------------------------------

    if encoding == "cp1252":

        warnings.append(
            "Decoded using cp1252 fallback. "
            "Verify the original file encoding."
        )

    elif encoding in (
        "utf-16-le",
        "utf-16-be",
    ):

        warnings.append(
            "UTF-16 encoding was inferred without a BOM."
        )

    # ----------------------------------------------
    # 8. Manual header warning
    # ----------------------------------------------

    if manual_header_selected and header_row > 0:

        warnings.append(
            "Manual header selection excluded "
            f"{header_row} preceding record(s) "
            "from transaction extraction. "
            "These records are retained as preamble."
        )

    # ----------------------------------------------
    # 9. Classify logical CSV records
    # ----------------------------------------------

    for index, row in enumerate(rows):

        record_number = index + 1

        # Preserve records before the selected header.
        if index < header_row:

            preamble_records.append(
                (record_number, row)
            )

            continue

        # Skip the selected transaction header.
        if index == header_row:

            continue

        # Track intentionally ignored blank records.
        if not row or not any(
            value.strip()
            for value in row
        ):

            ignored_blank_records.append(
                record_number
            )

            continue

        # Track repeated identical headers.
        if header_signature(row) == original_signature:

            repeated_header_records.append(
                record_number
            )

            continue

        # Retain structurally malformed records.
        if len(row) != expected_width:

            rejected_records.append(
                (record_number, row)
            )

            warnings.append(
                f"Record {record_number}: expected "
                f"{expected_width} columns, "
                f"found {len(row)}."
            )

            continue

        # Preserve accepted raw transaction values.
        valid_rows.append(row)

        source_records.append(
            record_number
        )

    # ----------------------------------------------
    # 10. Repeated header warnings
    # ----------------------------------------------

    if repeated_header_records:

        warnings.append(
            f"Skipped {len(repeated_header_records)} "
            "repeated header record(s)."
        )

    # ----------------------------------------------
    # 11. Verify record accounting
    # ----------------------------------------------

    accounted_count = (
        len(preamble_records)
        + 1
        + len(source_records)
        + len(rejected_records)
        + len(repeated_header_records)
        + len(ignored_blank_records)
    )

    if accounted_count != len(rows):

        raise ExtractionError(
            "Internal record accounting mismatch."
        )

    # ----------------------------------------------
    # 12. Prepare dataframe columns
    # ----------------------------------------------

    normalized_columns, valid_rows = prepare_columns(
        original_columns=original_columns,
        valid_rows=valid_rows,
        warnings=warnings,
        has_rejected_records=bool(rejected_records),
    )

    # ----------------------------------------------
    # 13. Construct dataframe
    # ----------------------------------------------

    dataframe = pd.DataFrame(
        valid_rows,
        columns=normalized_columns,
    )

    # ----------------------------------------------
    # 14. Return extraction result
    # ----------------------------------------------

    return ExtractionResult(
        dataframe=dataframe,
        encoding=encoding,
        delimiter=delimiter,
        header_row=header_row,
        original_columns=original_columns,
        warnings=warnings,
        rejected_records=rejected_records,
        source_records=source_records,
        preamble_records=preamble_records,
        repeated_header_records=repeated_header_records,
        ignored_blank_records=ignored_blank_records,
    )
