# Quick Start: Pre-Installing Data

## TL;DR - Just Tell Me What to Do

### Option 1: Enable Auto-Install for Small Datasets (Recommended)

1. Open `pharma_medicine_database/hooks.py`
2. Find `AUTO_INSTALL_CONFIG` (around line 16)
3. Change `False` to `True` for datasets you want:

```python
AUTO_INSTALL_CONFIG = {
    'demo_data': True,           # ✅ Keep this enabled
    'medicines_small': True,     # ✅ Enable 100 sample medicines
    'manufacturers': True,        # ✅ Enable manufacturers (636 records)
    'doctors': True,             # ✅ Enable doctors (673 records)
    'medical_tests': True,       # ✅ Enable medical tests (738 records)
    'medicines_full': False,     # ⚠️ Large - keep disabled
    'pharmacies': False,         # ⚠️ Very large - keep disabled
    'medical_facilities': False, # ⚠️ Large - keep disabled
    'imported_drugs': False,     # Optional - enable if needed
}
```

4. Upgrade module:
```bash
./odoo-bin -u pharma_medicine_database -d your_database
```

### Option 2: Add Data via XML (For Small Custom Datasets)

1. Open `data/preinstalled_medicine_data.xml`
2. Uncomment the example records or add your own
3. Upgrade module

```xml
<record id="my_medicine_1" model="pharma.medicine.database">
    <field name="manufacturer_name">Square Pharmaceuticals</field>
    <field name="brand_name">Napa</field>
    <field name="generic_name">Paracetamol</field>
    <field name="strength">500mg</field>
    <field name="medicine_type">tablet</field>
    <field name="database_type">allopathic</field>
    <field name="category">analgesic</field>
    <field name="price">1.50</field>
    <field name="is_prescription_required" eval="False"/>
</record>
```

---

## What Was Implemented?

### 1. Post-Install Hook System
- **File:** `hooks.py`
- **Purpose:** Automatically load CSV data when module is installed
- **Features:**
  - Batch processing for performance
  - Duplicate detection
  - Progress logging
  - Error handling
  - Configurable dataset selection

### 2. XML Data Template
- **File:** `data/preinstalled_medicine_data.xml`
- **Purpose:** Add small datasets directly in XML format
- **Use case:** Demo data, essential medicines, small curated lists

### 3. Comprehensive Documentation
- **File:** `DATA_PREINSTALL_GUIDE.md`
- **Purpose:** Complete guide for all approaches and use cases

---

## Quick Configuration Guide

### Recommended Setup by Use Case:

#### For Development/Testing:
```python
AUTO_INSTALL_CONFIG = {
    'demo_data': True,
    'medicines_small': True,     # Just 100 samples
    'manufacturers': False,
    'doctors': False,
    'medical_tests': False,
}
```

#### For Production (Small Clinic/Pharmacy):
```python
AUTO_INSTALL_CONFIG = {
    'demo_data': True,
    'medicines_small': True,     # 100 common medicines
    'manufacturers': True,        # All manufacturers
    'doctors': False,            # Add manually
    'medical_tests': True,       # Common tests
}
```

#### For Production (Hospital/Large Organization):
```python
AUTO_INSTALL_CONFIG = {
    'demo_data': True,
    'medicines_small': False,
    'medicines_full': True,      # ⚠️ All 44K+ medicines
    'manufacturers': True,
    'doctors': False,            # Too specific - add manually
    'medical_tests': True,
    'pharmacies': False,         # ⚠️ 168K+ - use wizard instead
    'medical_facilities': False, # ⚠️ 38K+ - use wizard instead
}
```

#### For Minimum Installation (Fastest):
```python
AUTO_INSTALL_CONFIG = {
    'demo_data': True,
    'medicines_small': False,
    'manufacturers': False,
    'doctors': False,
    'medical_tests': False,
}
```
*Then use the existing UI wizards to import data as needed.*

---

## Important Notes

### CSV File Locations
All CSV files should be in the `document/` folder:
```
pharma_medicine_database/
├── document/
│   ├── combined_medicine_database.csv          # All medicines
│   ├── combined_drug_manufacturers.csv         # Manufacturers
│   ├── imported_drugs_cleaned.csv              # Imported drugs
│   ├── allopathic_retail_pharmacy_list_data.csv # Pharmacies
│   ├── medical_facilities.csv                  # Hospitals/clinics
│   ├── doctor_list/cleaned_doctors_list.csv    # Doctors
│   └── medical_test/final_enhanced_medical_tests_with_references.csv
```

### CSV Column Mapping
The hook automatically maps common column name variations:
- `manufacturer_name`, `Manufacturer` → `manufacturer_name`
- `brand_name`, `Brand Name` → `brand_name`
- `generic_name`, `Generic Name`, `generic` → `generic_name`
- `strength`, `Strength` → `strength`

If your CSV uses different column names, edit the `_prepare_*_vals()` functions in `hooks.py`.

### Installation Time Estimates
- Demo data (10 records): < 1 second
- 100 sample medicines: ~1 second
- All manufacturers (636): ~2-3 seconds
- All doctors (673): ~2-3 seconds
- All medical tests (738): ~2-3 seconds
- All medicines (44K): ~30-60 seconds
- All pharmacies (168K): ~3-5 minutes ⚠️
- All medical facilities (38.8K): ~1-2 minutes

### Memory Usage
- Small datasets (< 1K): Minimal impact
- Medium datasets (1K-10K): ~50-100 MB
- Large datasets (10K-50K): ~100-500 MB
- Very large datasets (50K+): ~500MB-2GB

---

## Testing Your Setup

### 1. Check if Hook is Running
After module installation, check the log:
```bash
grep "BHPD" odoo.log
```

You should see:
```
Starting Bangladesh Health & Pharma Database (BHPD) Installation
Installing demo data...
Installing 100 sample medicines...
BHPD Installation Completed Successfully!
```

### 2. Verify Data Loaded
Go to Odoo and check:
- Pharma Database > Medicines
- Count should match what you enabled

### 3. Check for Errors
```bash
grep "ERROR\|Error" odoo.log | grep "pharma\|BHPD"
```

---

## Troubleshooting

### Hook Not Running?
Check these files:
1. `__init__.py` should have: `from .hooks import post_init_hook`
2. `__manifest__.py` should have: `'post_init_hook': 'post_init_hook',`

### CSV Not Found?
- Check file exists in `document/` folder
- Check exact file name (case-sensitive)
- Check file path in `hooks.py`

### Import Too Slow?
- Reduce batch size in `hooks.py`
- Install large datasets via UI wizards instead
- Disable datasets in `AUTO_INSTALL_CONFIG`

### Duplicates Created?
- The hook uses `skip_duplicates=True` by default
- If you still get duplicates, check your CSV for duplicate rows

---

## Going Further

### Add Your Own Dataset

1. Create CSV file in `document/` folder
2. Add installer function in `hooks.py`:
```python
def _install_my_dataset(env):
    csv_path = _get_csv_path(env, 'my_data.csv')
    # ... copy pattern from existing installers
```

3. Add to config:
```python
AUTO_INSTALL_CONFIG = {
    'my_dataset': True,
}
```

4. Call in `post_init_hook()`:
```python
if AUTO_INSTALL_CONFIG.get('my_dataset'):
    _install_my_dataset(env)
```

---

## Need More Help?

Read the full documentation: `DATA_PREINSTALL_GUIDE.md`

Contact: info@dotbdsolutions.com
