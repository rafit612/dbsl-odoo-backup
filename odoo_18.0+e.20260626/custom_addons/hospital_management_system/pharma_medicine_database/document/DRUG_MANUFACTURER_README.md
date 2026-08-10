# Drug Manufacturer Database

## 🏭 Overview

The drug manufacturer database system provides comprehensive management of pharmaceutical manufacturers across all medicine types, consolidated into a single optimized CSV file for efficient installation and management.

## 📊 Database Statistics

- **Total Records**: 636 manufacturers
- **File Size**: 65 KB
- **Database Types**:
  - 🏭 **Allopathic**: 315 manufacturers (49.5%)
  - 🌿 **Ayurvedic**: 206 manufacturers (32.4%)
  - 🌱 **Herbal**: 44 manufacturers (6.9%)
  - ⚗️ **Homeopathic**: 71 manufacturers (11.2%)

## 📋 Status Distribution

- **Functional**: 512 manufacturers (80.5%)
- **Suspended**: 118 manufacturers (18.6%)
- **Unknown**: 6 manufacturers (0.9%)

## 🎯 Key Features

### 📂 Unified Data Management
- **Single Combined File**: `combined_drug_manufacturers.csv` (65 KB)
- **Pre-categorized by Type**: Automatic classification by medicine database type
- **Sequential SL Numbers**: Continuous numbering (1-636) across all manufacturer types
- **License Tracking**: Comprehensive license information and validity monitoring

### 🔍 Advanced Filtering & Search
- **Database Type Filtering**: Filter by Allopathic, Ayurvedic, Herbal, Homeopathic
- **Status-based Views**: Functional, Suspended, Non-functional manufacturers
- **License Status Tracking**: Valid, Expiring Soon, Expired licenses
- **Geographic Search**: Search by district and address
- **License Number Search**: Search across all license types

### ⚡ Performance Benefits
- **Fast Installation**: 2-5 minutes installation time
- **Memory Optimized**: Efficient single-file processing
- **Real-time Monitoring**: License expiry tracking and status updates
- **Batch Processing**: Optimized for quick installation

## 📁 Data Structure

### Combined CSV Format
```csv
sl,database_type,name,address,status,license_biological,license_non_biological,license_general,license_valid_upto,district
1,allopathic,Advanced Chemical Industries Limited,"Godnail, Narayangonj",functional,051,213,,,
316,ayurvedic,A H Laboratories (Ay),"Bhavon, Satkhira More, Sharsha, Jessore",functional,,,AY-194,,Jessore
```

### License Information Mapping
| Manufacturer Type | License Fields | Additional Info |
|-------------------|----------------|-----------------|
| Allopathic | Biological + Non-Biological License Numbers | License Valid Upto Date |
| Ayurvedic | General License Number | District Information |
| Herbal | General License Number | District Information |
| Homeopathic | General License Number | District Information |

## 🚀 Installation Process

### 1. Automatic CSV Generation
```bash
cd /path/to/pharma_medicine_database/document
python3 combine_drug_manufacturers.py
```

### 2. Odoo Installation Interface
1. Navigate to **💊 Pharma Medicine Database** → **Import/Export**
2. Click **🏭 Install Complete Drug Manufacturer Database (636+)**
3. Configure options:
   - **Skip Duplicates**: Recommended for clean installation
   - **Batch Size**: Default 200 (optimized for speed)
4. Click **🚀 Start Installation**

### 3. Installation Statistics
- **Processing Time**: 2-5 minutes
- **Progress Tracking**: Real-time installation progress
- **Type Breakdown**: Statistics by manufacturer type
- **Status Summary**: Installation logs with detailed information

## 📋 Menu Structure

### Organized Navigation
```
💊 Pharma Medicine Database
├── 📋 All Medicines
├── Manage Database
├── Import/Export
│   └── 🏭 Install Complete Drug Manufacturer Database (636+)
├── 🏥 Retail Pharmacy List
└── 🏭 Drug Manufacturers (expandable)
    ├── 🏭 All Manufacturers
    ├── 🏭 Allopathic
    ├── 🌿 Ayurvedic
    ├── 🌱 Herbal
    ├── ⚗️ Homeopathic
    ├── ✅ Functional
    └── ⚠️ Suspended
```

## 🔧 Data Model Features

### Core Fields
- **Basic Info**: Name, Address, District, Database Type
- **License Management**: Multiple license types with validity tracking
- **Status Monitoring**: Operational status with automatic categorization
- **Computed Fields**: License status, total licenses count

### Smart Features
- **License Expiry Alerts**: 90-day warning for expiring licenses
- **Status-based Filtering**: Quick access to operational status groups
- **Geographic Organization**: District-wise manufacturer listing
- **Type-based Views**: Dedicated views for each medicine type

## 📈 Advanced Views

### List View Features
- **Multi-column Display**: Name, Type, District, Status, License Info
- **Sortable Columns**: Sort by any field
- **Optional Fields**: Show/hide additional information
- **Status Indicators**: Visual status representation

### Kanban View Features
- **Card-based Layout**: Visual manufacturer cards
- **Status Badges**: Color-coded status indicators
- **License Status**: Visual license validity indicators
- **Type Grouping**: Automatic grouping by database type

### Form View Features
- **Comprehensive Details**: All manufacturer information
- **License Management**: Detailed license tracking
- **Status Monitoring**: Current operational status
- **Notes & History**: Additional information tracking

## 🔍 Search & Filter Capabilities

### Quick Filters
- **By Database Type**: Allopathic, Ayurvedic, Herbal, Homeopathic
- **By Status**: Functional, Suspended, Non-functional
- **By License Status**: Valid, Expiring Soon, Expired
- **Active Only**: Hide inactive manufacturers

### Advanced Search
- **Name Search**: Search manufacturer names
- **District Search**: Filter by geographic location
- **License Search**: Search across all license numbers
- **Address Search**: Full-text address search

### Grouping Options
- **Database Type**: Group by manufacturer type
- **Status**: Group by operational status
- **License Status**: Group by license validity
- **District**: Geographic grouping

## 🛠 Maintenance & Updates

### Data Updates
1. **Source Files**: Update individual manufacturer files in `drug_manufacture/`
2. **Regeneration**: Run `combine_drug_manufacturers.py` script
3. **Re-installation**: Use the installer to update database

### Backup Strategy
- **Primary**: `combined_drug_manufacturers.csv` (65 KB)
- **Source Files**: Individual files in `drug_manufacture/` folder
- **Generation Script**: `combine_drug_manufacturers.py`

## 🎉 Business Benefits

### 📊 Comprehensive Coverage
- **Complete Database**: All manufacturer types in one system
- **License Compliance**: Track license validity and renewals
- **Status Monitoring**: Monitor operational status changes
- **Geographic Coverage**: Complete district-wise information

### ⚡ Operational Efficiency
- **Fast Access**: Quick manufacturer lookup and filtering
- **Status Tracking**: Real-time operational status monitoring
- **License Alerts**: Proactive license expiry management
- **Type-based Organization**: Efficient manufacturer categorization

### 🔍 Strategic Insights
- **Market Analysis**: Manufacturer distribution by type and region
- **Compliance Monitoring**: Track license validity across database
- **Operational Overview**: Monitor functional vs suspended manufacturers
- **Geographic Distribution**: District-wise manufacturer presence

This drug manufacturer database provides a comprehensive, efficient solution for managing pharmaceutical manufacturer information across all medicine types while maintaining optimal performance and user experience.