# 🔐 Hospital Management System - User Permission Guide

## Overview
This guide explains how to assign detailed permissions to users for different modules in the Hospital Management System.

## 📋 Available Permission Levels

### 🚫 **No Access**
- Users cannot see or interact with the module at all
- Complete restriction from the functionality

### 👀 **Read Only**
- Users can view records but cannot modify, create, or delete
- Perfect for observers, auditors, or reporting staff

### ➕ **Create Only (No Edit)**
- Users can create new records but cannot modify existing ones
- Ideal for data entry roles where editing should be restricted

### ✏️ **Full Access (No Delete)**
- Users can read, create, and modify records
- Cannot delete records (safety measure)
- Standard access level for most operational staff

### 🗑️ **Full Access (Including Delete)**
- Complete access including delete permissions
- Reserved for managers and supervisors

## 🏥 Available Modules

### 1. **Patient Registration**
- Controls access to patient records and registration
- **Groups Available:**
  - Patient Registration - No Access
  - Patient Registration - Read Only
  - Patient Registration - Create Only
  - Patient Registration - Full (No Delete)
  - Patient Registration - Full + Delete

### 2. **Appointments**
- Controls access to appointment scheduling and management
- **Groups Available:**
  - Appointments - No Access
  - Appointments - Read Only
  - Appointments - Create Only
  - Appointments - Full (No Delete)
  - Appointments - Full + Delete

### 3. **HT Consultant**
- Controls access to Hair Transplant consultation records
- **Groups Available:**
  - HT Consultant - No Access
  - HT Consultant - Read Only
  - HT Consultant - Create Only
  - HT Consultant - Full (No Delete)
  - HT Consultant - Full + Delete

### 4. **Aesthetic History**
- Controls access to aesthetic treatment and skin vital records
- **Groups Available:**
  - Aesthetic History - No Access
  - Aesthetic History - Read Only
  - Aesthetic History - Create Only
  - Aesthetic History - Full (No Delete)
  - Aesthetic History - Full + Delete

### 5. **User Activity Log**
- Controls access to user activity tracking and logs
- **Groups Available:**
  - User Activity Log - No Access
  - User Activity Log - Read Only
  - User Activity Log - Create Only
  - User Activity Log - Full (No Delete)
  - User Activity Log - Full + Delete

### 6. **Login Audit Logs**
- Controls access to login audit and security logs
- **Groups Available:**
  - Login Audit Logs - No Access
  - Login Audit Logs - Read Only
  - Login Audit Logs - Create Only
  - Login Audit Logs - Full (No Delete)
  - Login Audit Logs - Full + Delete

### 7. **User Performance Dashboard**
- Controls access to performance metrics and dashboards
- **Groups Available:**
  - User Performance Dashboard - No Access
  - User Performance Dashboard - Read Only
  - User Performance Dashboard - Create Only
  - User Performance Dashboard - Full (No Delete)
  - User Performance Dashboard - Full + Delete

## 🎭 Pre-defined Roles

For convenience, we've created pre-defined roles that combine appropriate permissions:

### 🏥 **Reception Staff Role**
- Patient Registration: Full (No Delete)
- Appointments: Full (No Delete)
- HT Consultant: Read Only
- Aesthetic History: Read Only
- User Activity Log: Create Only
- Login Audit Logs: Read Only
- User Performance Dashboard: Read Only

### 👨‍⚕️ **Medical Staff Role**
- Patient Registration: Read Only
- Appointments: Full (No Delete)
- HT Consultant: Full (No Delete)
- Aesthetic History: Full (No Delete)
- User Activity Log: Create Only
- Login Audit Logs: No Access
- User Performance Dashboard: Read Only

### 👔 **Supervisor Role**
- Patient Registration: Full (No Delete)
- Appointments: Full + Delete
- HT Consultant: Full (No Delete)
- Aesthetic History: Full (No Delete)
- User Activity Log: Read Only
- Login Audit Logs: Read Only
- User Performance Dashboard: Full (No Delete)

### 👨‍💼 **Manager Role**
- All Modules: Full + Delete (Complete Access)

### 👁️ **Read Only Observer Role**
- All Modules: Read Only (Perfect for auditors and reporting)

## 📝 How to Assign Permissions

### Method 1: Using Pre-defined Roles (Recommended)
1. Go to **Settings** → **Users & Companies** → **Users**
2. Select the user you want to configure
3. Go to the **Access Rights** tab
4. In the **Hospital Management** section, select one of the pre-defined roles:
   - 🏥 Reception Staff Role
   - 👨‍⚕️ Medical Staff Role
   - 👔 Supervisor Role
   - 👨‍💼 Manager Role
   - 👁️ Read Only Observer Role

### Method 2: Custom Permission Assignment
1. Go to **Settings** → **Users & Companies** → **Users**
2. Select the user you want to configure
3. Go to the **Access Rights** tab
4. In the **Hospital Management** section, individually select permissions for each module:
   - Choose the appropriate access level for each module
   - Mix and match as needed for custom roles

## 🛡️ Security Features

### Record-Level Security
- **Own Records Only**: Some permissions limit users to only see/edit records they created
- **Department-Based**: Users can only access records from their department
- **Time-Based**: Some permissions are limited to recent records (e.g., last 30 days)
- **Team-Based**: Supervisors can see records of their team members

### Advanced Rules
- **Current Day Appointments**: Reception staff can only manage today's appointments
- **Future Appointments**: Some users can only create future appointments
- **Recent Activity Logs**: Limited historical data access for security
- **Manager Override**: Managers always have full access regardless of other rules

## 💡 Best Practices

### 🔒 **Security Guidelines**
- Always assign the minimum required permissions
- Use pre-defined roles when possible
- Regularly review and audit user permissions
- Monitor user activity through audit logs

### 👥 **Role Assignment Tips**
- **New Reception Staff**: Start with Reception Staff Role
- **Doctors/Nurses**: Use Medical Staff Role
- **Department Heads**: Use Supervisor Role
- **IT/Admin**: Use Manager Role
- **Auditors/Reporters**: Use Read Only Observer Role

### 📊 **Permission Monitoring**
- Check User Activity Logs regularly
- Review Login Audit Logs for security
- Monitor User Performance Dashboard for productivity
- Update permissions as roles change

## 🔧 Troubleshooting

### Common Issues
1. **User Can't See Module**: Check if they have "No Access" permission
2. **User Can't Edit**: Verify they have write permissions (not just read-only)
3. **User Can't Delete**: Check if they have delete permissions
4. **User Sees Too Much Data**: Review record-level security rules

### Permission Conflicts
- Pre-defined roles override individual permissions
- Manager role always has full access
- Record rules may further restrict access even with permissions

## 📞 Support

For technical support or questions about the permission system, contact your system administrator or IT support team.

---

*This permission system provides granular control over your Hospital Management System, ensuring data security while maintaining operational efficiency.*