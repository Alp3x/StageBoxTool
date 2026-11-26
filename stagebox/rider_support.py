"""Optional artist rider importer (rider_import.py + pdfplumber). RI is None when unavailable."""
try:                                    # optional: artist rider PDF importer (rider_import.py + pdfplumber)
    import rider_import as RI
    if RI.pdfplumber is None:
        RI = None
except Exception:                       # noqa: BLE001
    RI = None
