# Pre-Installing Data in Pharma Medicine Database Module

This guide explains how to pre-install data (medicines, pharmacies, doctors, etc.) when the module is installed, instead of manually importing via CSV.

## Table of Contents
1. [Overview](#overview)
2. [Three Approaches](#three-approaches)
3. [Approach 1: XML Data Files](#approach-1-xml-data-files)
4. [Approach 2: Post-Install Hook (Recommended)](#approach-2-post-install-hook-recommended)
5. [Approach 3: CSV Files in Manifest](#approach-3-csv-files-in-manifest)
6. [Configuration](#configuration)
7. [Testing](#testing)
8. [Troubleshooting](#troubleshooting)

---

## Overview

Odoo provides several methods to automatically load data when a module is installed:

| Method | Best For | Pros | Cons |
|--------|----------|------|------|
| **XML Data Files** | Small datasets (< 5K records) | Simple, version-controlled | Slow for large datasets |
| **Post-Install Hook** | Large datasets (50K+ records) | Fast, efficient, flexible | More complex setup |
| **CSV in Manifest** | Medium datasets (5K-50K) | Easy to maintain | Limited control |

---

## Three Approaches

### Approach 1: XML Data Files

**Best for:** Demo data, essential medicines, small curated datasets

#### How to Use:

1. Edit `data/preinstalled_medicine_data.xml`
2. Uncomment the example records or add new ones:

```xml
<record id="unique_medicine_id" model="pharma.medicine.database">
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

3. The file is already included in `__manifest__.py`
4. Upgrade/reinstall the module

#### Pros:
- Simple and straightforward
- Easy to read and maintain
- Good for version control
- Can use `noupdate="1"` to prevent updates on upgrade

#### Cons:
- Not efficient for large datasets (44K+ medicines)
- Makes module loading slower
- Difficult to maintain large XML files

---

### Approach 2: Post-Install Hook (Recommended)

**Best for:** Large datasets (44K+ medicines, 168K+ pharmacies, 38.8K+ hospitals)

This approach uses Python code to load CSV files after module installation.

#### How It Works:

The `hooks.py` file contains:
- `post_init_hook()` - Main function called after installation
- Individual installer functions for each dataset type
- CSV parsing and data preparation functions

#### Configuration:

Edit `hooks.py` and modify the `AUTO_INSTALL_CONFIG` dictionary:

```python
AUTO_INSTALL_CONFIG = {
    'demo_data': True,           # Small demo dataset (10 records)
    'medicines_small': False,    # Install 100 sample medicines
    'medicines_full': False,     # Install full medicine database (44K+)
    'manufacturers': False,      # Install manufacturers (636+)
    'imported_drugs': False,     # Install imported drugs (1.1K+)
    'pharmacies': False,         # Install pharmacies (168K+) - WARNING: LARGE
    'medical_facilities': False, # Install medical facilities (38.8K+)
    'doctors': False,            # Install doctors (673+)
    'medical_tests': False,      # Install medical tests (738+)
}
```

#### To Enable Auto-Installation:

1. Open `hooks.py`
2. Set desired datasets to `True`:

```python
AUTO_INSTALL_CONFIG = {
    'demo_data': True,
    'medicines_small': True,     # Changed to True
    'manufacturers': True,        # Changed to True
    'doctors': True,             # Changed to True
    'medical_tests': True,       # Changed to True
}
```

3. Save and upgrade the module:

```bash
./odoo-bin -u pharma_medicine_database -d your_database
```

#### Pros:
- Extremely fast for large datasets
- Can commit in batches to prevent memory issues
- Full control over import process
- Progress logging
- Error handling and recovery
- Can skip duplicates automatically

#### Cons:
- More complex than XML
- Requires Python knowledge to modify
- Data not visible in module files (stored in CSV)

---

### Approach 3: CSV Files in Manifest

**Best for:** Medium datasets, simple data structures

#### How to Use:

1. Prepare your CSV file with proper column names matching model fields
2. Add to `__manifest__.py`:

```python
'data': [
    # ... other files
    'data/preinstalled_medicines.csv',
],
```

3. CSV format example (`data/preinstalled_medicines.csv`):

```csv
id,manufacturer_name,brand_name,generic_name,strength,medicine_type,database_type,category,price
pharma_med_001,Square Pharmaceuticals,Napa,Paracetamol,500mg,tablet,allopathic,analgesic,1.50
pharma_med_002,Beximco,Moxacil,Amoxicillin,500mg,capsule,allopathic,antibiotic,5.00
```

#### Important CSV Rules:
- First row must be column headers (field names)
- Use `id` column for external IDs (optional but recommended)
- Boolean fields: use `True`/`False` or `1`/`0`
- Leave empty for optional fields

#### Pros:
- Easy to prepare data in spreadsheet software
- Simpler than XML for many records
- Good for tabular data

#### Cons:
- Limited to simple data structures
- No conditional logic
- Less control over import process
- Can't handle related fields easily

---

## Configuration

### Customizing CSV Field Mapping

If your CSV columns don't match model field names, edit the preparation functions in `hooks.py`:

```python
def _prepare_medicine_vals(row):
    vals = {
        'manufacturer_name': row.get('manufacturer_name') or row.get('Manufacturer') or 'Unknown',
        'brand_name': row.get('brand_name') or row.get('Brand Name') or '',
        'generic_name': row.get('generic_name') or row.get('Generic Name') or '',
        'strength': row.get('strength') or row.get('Strength') or '',
        # Add more field mappings here
    }
    return vals
```

### Adding New Datasets

To add a new dataset type:

1. Create a CSV file in the `document/` folder
2. Add an installer function in `hooks.py`:

```python
def _install_your_dataset(env):
    """Install your dataset"""
    _logger.info("Installing your dataset...")

    csv_path = _get_csv_path(env, 'your_dataset.csv')
    if not csv_path:
        return

    try:
        Model = env['your.model.name']
        installed_count = 0
        batch_size = 100

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_your_vals(row)
                if vals:
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Model.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    batch = []

            if batch:
                Model.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)

        env.cr.commit()
        _logger.info(f"Installed {installed_count} records successfully")

    except Exception as e:
        _logger.error(f"Error installing dataset: {str(e)}", exc_info=True)


def _prepare_your_vals(row):
    """Prepare values from CSV row"""
    vals = {
        'name': row.get('name') or '',
        # Add your fields here
    }
    return vals if vals.get('name') else None
```

3. Add to `AUTO_INSTALL_CONFIG`:

```python
AUTO_INSTALL_CONFIG = {
    # ... existing configs
    'your_dataset': False,
}
```

4. Call in `post_init_hook()`:

```python
if AUTO_INSTALL_CONFIG.get('your_dataset'):
    _install_your_dataset(env)
```

---

## Testing

### Test with Fresh Installation:

```bash
# Drop and recreate database
dropdb your_database
createdb your_database

# Install module
./odoo-bin -d your_database -i pharma_medicine_database --stop-after-init

# Check logs for installation progress
```

### Test with Module Upgrade:

```bash
# Upgrade existing installation
./odoo-bin -d your_database -u pharma_medicine_database --stop-after-init
```

### Verify Installation:

1. Log into Odoo
2. Go to Pharma Database menu
3. Check record counts:
   - Medicines: Settings > Technical > Database Structure > Models > `pharma.medicine.database`
   - Check "Record Count"

### Check Logs:

```bash
# Watch installation progress
tail -f odoo.log | grep "BHPD\|pharma\|Installing"
```

---

## Troubleshooting

### Issue: Hook not running

**Solution:**
- Ensure `hooks.py` is in module root directory
- Check `__init__.py` imports the hook:
  ```python
  from .hooks import post_init_hook
  ```
- Verify `__manifest__.py` includes:
  ```python
  'post_init_hook': 'post_init_hook',
  ```

### Issue: CSV file not found

**Solution:**
- Check file path in `_get_csv_path()` function
- Ensure CSV file exists in `document/` folder
- Verify file name matches exactly (case-sensitive)

### Issue: Import is too slow

**Solution:**
- Increase batch size in installer functions
- Disable duplicate checking: remove `with_context(skip_duplicates=True)`
- Use raw SQL for ultra-fast imports (advanced)

### Issue: Memory errors with large datasets

**Solution:**
- Reduce batch size
- Add more frequent `env.cr.commit()` calls
- Install datasets one at a time
- Increase PostgreSQL `shared_buffers` setting

### Issue: Duplicate records

**Solution:**
- Ensure `with_context(skip_duplicates=True)` is used
- Check model's `_check_duplicate_medicine` constraint
- Use unique external IDs in XML data

### Issue: Data not appearing after installation

**Solution:**
- Check if data was actually loaded (check logs)
- Verify model permissions in `ir.model.access.csv`
- Clear browser cache
- Check if records have `is_active=False`

---

## Performance Tips

### For Small Datasets (< 5K records):
- Use XML data files
- Simple and maintainable
- Good for version control

### For Medium Datasets (5K-50K records):
- Use post-install hook with batch size 100-500
- Commit every 5,000 records
- Enable duplicate checking

### For Large Datasets (50K+ records):
- Use post-install hook with batch size 1,000-5,000
- Commit every 10,000 records
- Disable duplicate checking during initial install
- Consider using direct SQL for 100K+ records

### Ultra-Fast Import (Advanced):

For datasets with 100K+ records, use direct SQL:

```python
def _install_ultra_large_dataset(env):
    csv_path = _get_csv_path(env, 'huge_dataset.csv')

    with open(csv_path, 'r', encoding='utf-8') as f:
        # Skip header
        next(f)

        # Use COPY command for ultra-fast import
        env.cr.copy_from(
            f,
            'pharma_medicine_database',
            columns=['manufacturer_name', 'generic_name', 'strength', 'price']
        )

    env.cr.commit()
```

---

## Summary

| Dataset Size | Recommended Approach | Installation Time |
|--------------|---------------------|-------------------|
| < 100 records | XML Data Files | < 1 second |
| 100-5,000 | XML or Post-Install Hook | 1-10 seconds |
| 5,000-50,000 | Post-Install Hook | 10-60 seconds |
| 50,000-200,000 | Post-Install Hook (optimized) | 1-5 minutes |
| 200,000+ | Post-Install Hook + SQL | 5-15 minutes |

**Recommended Configuration for Your Module:**
```python
AUTO_INSTALL_CONFIG = {
    'demo_data': True,           # Always include demo data
    'medicines_small': True,     # 100 common medicines for quick setup
    'manufacturers': True,        # Small dataset (636 records)
    'doctors': True,             # Small dataset (673 records)
    'medical_tests': True,       # Small dataset (738 records)
    'medicines_full': False,     # Let users install via wizard (44K+)
    'pharmacies': False,         # Let users install via wizard (168K+)
    'medical_facilities': False, # Let users install via wizard (38.8K+)
    'imported_drugs': False,     # Let users install via wizard (1.1K+)
}
```

This gives users a functional system immediately while keeping installation fast. Large datasets can be installed via the existing UI wizards.

---

## Need Help?

- Check Odoo logs: `tail -f odoo.log`
- Enable debug mode in Odoo
- Test with small dataset first
- Contact: info@dotbdsolutions.com
