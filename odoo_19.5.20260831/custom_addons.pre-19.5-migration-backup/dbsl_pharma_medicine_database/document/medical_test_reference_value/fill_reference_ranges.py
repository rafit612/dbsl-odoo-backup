
import csv

def get_reference_values(file_path):
    """
    Parses the reference values file and returns a dictionary.
    """
    reference_values = {}
    with open(file_path, 'r') as f:
        lines = f.readlines()

    category = None
    for line in lines:
        line = line.strip()
        if not line or line.startswith('"The values listed below'):
            continue

        if line.endswith(':'):
            category = line[:-1]
            continue

        if ':' in line:
            parts = line.split(':', 1)
            test_name = parts[0].strip()
            value = parts[1].strip()
            reference_values[test_name] = value

    return reference_values

def fill_reference_ranges(database_file, reference_values_file):
    """
    Fills the reference range columns in the medical test database.
    """
    reference_values = get_reference_values(reference_values_file)

    with open(database_file, 'r') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        headers = reader.fieldnames

    for row in rows:
        test_name = row.get("Test Name")
        if test_name and test_name in reference_values:
            reference_value = reference_values[test_name]
            # This is a simplistic approach. The logic to distinguish between male, female, and child
            # would need to be more sophisticated, likely involving more detailed parsing of the
            # reference_value string.
            if not row.get("Reference Range (Male)"):
                row["Reference Range (Male)"] = reference_value
            if not row.get("Reference Range (Female)"):
                row["Reference Range (Female)"] = reference_value
            if not row.get("Reference Range (Child)"):
                row["Reference Range (Child)"] = reference_value

    with open(database_file, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)

if __name__ == "__main__":
    database_csv = "Medical Test Database (Laboratory Tests  Diagnostics) (medical.test).csv"
    reference_csv = "medical_test_reference_value.csv"
    fill_reference_ranges(database_csv, reference_csv)
    print(f"Finished updating {database_csv}")
