import csv
import io

def get_reference_values(file_path):
    """
    Parses the reference values file and returns a dictionary mapping test names to values.
    """
    reference_values = {}
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Error: The file {file_path} was not found.")
        return None

    for line in lines:
        line = line.strip()
        if ':' in line:
            parts = line.split(':', 1)
            test_name = parts[0].strip().lower()
            value = parts[1].strip()
            reference_values[test_name] = value
    return reference_values

def fill_reference_ranges(database_file, reference_values):
    """
    Fills the reference range columns in the medical test database.
    """
    try:
        with open(database_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            headers = reader.fieldnames
    except FileNotFoundError:
        print(f"Error: The file {database_file} was not found.")
        return

    if not headers or 'Reference Range (Male)' not in headers:
        print("Error: The database file does not have the expected columns.")
        return

    for row in rows:
        test_name = row.get("Test Name")
        if not test_name:
            continue

        test_name_lower = test_name.lower()
        # Find the best matching reference value
        best_match_key = None
        for ref_key in reference_values.keys():
            if ref_key in test_name_lower:
                best_match_key = ref_key
                break
        
        if best_match_key:
            ref_value = reference_values[best_match_key]
            male_range = ''
            female_range = ''

            # Simple parsing for gender-specific values
            if "males:" in ref_value.lower() and "females:" in ref_value.lower():
                try:
                    male_part = ref_value.lower().split("males:")[1]
                    male_range = male_part.split(';')[0].strip()
                except IndexError:
                    pass
                try:
                    female_part = ref_value.lower().split("females:")[1]
                    female_range = female_part.split(';')[0].strip()
                except IndexError:
                    pass
            else:
                # If no gender is specified, apply to all
                male_range = ref_value
                female_range = ref_value
                row["Reference Range (Child)"] = ref_value

            row["Reference Range (Male)"] = male_range
            row["Reference Range (Female)"] = female_range

    # Write the updated data back to the file
    try:
        with open(database_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)
        print(f"Successfully updated {database_file}")
    except IOError:
        print(f"Error: Could not write to {database_file}")

if __name__ == "__main__":
    db_file = 'Medical Test Database (Laboratory Tests  Diagnostics) (medical.test).csv'
    ref_file = 'medical_test_reference_value.csv'
    
    print("Starting the update process...")
    reference_dict = get_reference_values(ref_file)
    if reference_dict:
        fill_reference_ranges(db_file, reference_dict)
    print("Update process finished.")
