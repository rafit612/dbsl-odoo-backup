# UptimeNinja - External Website Uptime & Performance Monitor

[![License: LGPL-3](https://img.shields.io/badge/License-LGPL%203-blue.svg)](https://www.gnu.org/licenses/lgpl-3.0)
[![Odoo Version](https://img.shields.io/badge/Odoo-18.0-purple.svg)](https://www.odoo.com)
[![UptimeRobot API](https://img.shields.io/badge/UptimeRobot-v3%20API-green.svg)](https://uptimerobot.com)

**Professional external website monitoring solution for Odoo 18** - Monitor your websites, APIs, and servers from multiple global locations using UptimeRobot's proven infrastructure.

Unlike internal monitoring tools that only check from your Odoo server, this app provides true external monitoring from UptimeRobot's worldwide network, ensuring you get real uptime data from your users' perspective.

![Dashboard Preview](static/description/icon.svg)

## 🌟 Why Choose This App?

| Feature | This App | Other Monitoring Apps | Server Monitoring Apps |
|---------|----------|----------------------|------------------------|
| **External Website Monitoring** | ✅ | ❌ | ❌ |
| **Multi-Protocol Support** | ✅ | Partial | ❌ |
| **Public Status Pages** | ✅ | ❌ | ❌ |
| **SSL Certificate Monitoring** | ✅ | ❌ | ❌ |
| **Global Monitoring Locations** | ✅ | ❌ | ❌ |
| **Beautiful Real-Time Dashboard** | ✅ | Basic | ✅ |
| **Typical Price** | Free - $20 | $100+ | $10+ |

### Key Differentiators

- 🌍 **True External Monitoring**: Monitor from UptimeRobot's global network, not just your server
- 🔒 **SSL Certificate Tracking**: Never let certificates expire unexpectedly
- 📊 **Public Status Pages**: Keep customers informed with transparent status pages
- 💰 **Free Tier Available**: Use UptimeRobot's free plan (50 monitors)
- ⚡ **50-Second Check Intervals**: Industry-leading monitoring frequency
- 🎯 **Multi-Protocol**: HTTP(S), Ping, Port, and Keyword monitoring

## 📋 Table of Contents

- [Features](#-features)
- [Requirements](#-requirements)
- [Installation](#-installation)
- [Configuration](#-configuration)
- [Usage](#-usage)
- [Uptime Statistics](#-uptime-statistics)
- [API Integration](#-api-integration)
- [Cron Jobs](#-cron-jobs)
- [Security](#-security)
- [Troubleshooting](#-troubleshooting)
- [Contributing](#-contributing)
- [License](#-license)

## ✨ Features

### Core Monitoring Capabilities

- **Multi-Protocol Monitoring**
  - HTTP/HTTPS monitoring with custom headers and authentication
  - Ping monitoring for network availability
  - Port monitoring (FTP, SMTP, POP3, IMAP, HTTP, HTTPS, Custom)
  - Keyword monitoring with case-sensitive/insensitive options

- **Advanced Statistics**
  - Real-time uptime percentage calculation
  - Total up days and down days tracking
  - Cumulative up time and down time in hours
  - Response time analytics (average, min, max)
  - SSL certificate expiry monitoring and alerts
  - Automated statistics calculation every 30 minutes

- **Smart Notifications**
  - Instant Odoo inbox notifications when monitors go down
  - Customizable notification rules per monitor
  - Multi-user notification support
  - Status change tracking with previous state comparison

- **Public Status Pages (PSPs)**
  - Create and manage public status pages
  - Custom domain support
  - Sortable monitor displays
  - One-click access to public pages

- **Maintenance Windows**
  - Schedule one-time or recurring maintenance windows
  - Daily, weekly, and monthly recurrence options
  - Prevent false alerts during planned maintenance
  - State tracking (Scheduled, Active, Completed)

- **Integrations & Contacts**
  - Alert contact management (Email, SMS, Voice, Webhook)
  - Third-party integrations (Slack, Discord, Telegram, PagerDuty)
  - Flexible notification routing

### Dashboard & Analytics

- **Real-Time OWL Dashboard**
  - Live KPI cards showing total monitors, uptime %, response times
  - Status distribution charts
  - Monitor type distribution
  - SSL certificate expiry warnings
  - Response time distribution (Fast < 100ms, Moderate 100-500ms, Slow > 500ms)
  - Auto-refresh every 10 minutes

- **BI Analytics Integration**
  - Monitor historical data
  - Trend analysis
  - Performance insights
  - Downtime reports

## 📦 Requirements

- Odoo 18.0
- Python 3.10+
- **UptimeRobot Account** (Free or Paid plan)
- UptimeRobot API Key (v3)
- Python packages:
  - `requests` (for API calls)

### 📋 UptimeRobot Plan Requirements

**This module works with BOTH free and paid UptimeRobot plans**, but some features require a paid subscription:

#### ✅ FREE Plan (50 monitors - $0/month)
- Up to **50 monitors**
- **5-minute** check intervals
- **1 public status page** (basic)
- **5 integrations** (Email, Slack, Discord, Webhook, etc.)
- Basic email alerts
- ✨ **Full Odoo integration features**

#### ⭐ PAID Plans Required For:
- **Maintenance Windows** ⚠️ (requires Solo plan ~$7/month or higher)
- Faster check intervals (1-minute or 30-second)
- More than 50 monitors
- Multiple public status pages (3+)
- All 12 integrations
- SMS/Voice alerts with included credits

💡 **Good News:** Most users can start with the **FREE plan** and upgrade later if they need maintenance windows or more monitors.

📖 See [UptimeRobot Pricing](https://uptimerobot.com/pricing/) for detailed comparison

## 🚀 Installation

### 1. Download the Module

```bash
cd /path/to/odoo/custom_addons
git clone <repository-url> uptime_monitor
# or copy the uptime_monitor folder to your custom addons directory
```

### 2. Install Dependencies

```bash
pip install requests
```

### 3. Update Odoo Configuration

Add the custom addons path to your `odoo.conf`:

```ini
[options]
addons_path = /path/to/odoo/addons,/path/to/odoo/custom_addons
```

### 4. Restart Odoo

```bash
sudo systemctl restart odoo
# or
./odoo-bin -c /path/to/odoo.conf
```

### 5. Install the Module

1. Go to **Apps** menu in Odoo
2. Click **Update Apps List**
3. Search for "Website Uptime & Performance Monitor"
4. Click **Install**

## ⚙️ Configuration

### 1. Get UptimeRobot API Key

1. Sign up or log in to [UptimeRobot](https://uptimerobot.com)
2. Go to [My Settings](https://uptimerobot.com/dashboard#mySettings)
3. Scroll down to **API Settings**
4. Copy your **Main API Key** (starts with `u2002630-...`)

### 2. Configure the Module

1. In Odoo, go to **Settings** → **Uptime Monitor**
2. Enter your **UptimeRobot API Key**
3. Configure synchronization settings:
   - **Enable Auto Sync**: Enable automatic synchronization
   - **Sync Interval**: Set interval (minimum 10 minutes, default: 10)
4. Click **Save**

### 3. Test Connection

1. In Settings → Uptime Monitor
2. Click **Test Connection & Import Monitors**
3. Verify the connection is successful
4. Optionally import existing monitors from UptimeRobot

## 📊 Usage

### Creating a Monitor

#### Option 1: Create in Odoo

1. Go to **Uptime Monitor** → **Monitors**
2. Click **Create**
3. Fill in the details:
   - **Name**: Friendly name for the monitor
   - **Type**: HTTP(s), Ping, Port, or Keyword
   - **URL**: The URL or IP to monitor
   - **Check Interval**: How often to check (in seconds)
   - **Timeout**: Request timeout (in seconds)
4. Configure notifications:
   - Enable **Notify When Down**
   - Select users to notify from **Notify Users**
5. Click **Save**
6. Click **Create in UptimeRobot** to sync with UptimeRobot

#### Option 2: Import from UptimeRobot

1. Go to **Uptime Monitor** → **Monitors**
2. Click **Import All Monitors**
3. All existing monitors from UptimeRobot will be imported

### Viewing Dashboard

1. Go to **Uptime Monitor** → **Dashboard**
2. View real-time statistics:
   - Total monitors and their status
   - Average uptime percentage
   - Average response time
   - SSL certificates expiring soon
   - Monitor status distribution charts
3. Click **Sync All Monitors** to manually refresh data

### Managing Public Status Pages

1. Go to **Uptime Monitor** → **Status Pages**
2. Create or import status pages
3. Configure monitors to display
4. Click **Open Public Page** to view

### Scheduling Maintenance

1. Go to **Uptime Monitor** → **Maintenance Windows**
2. Click **Create**
3. Set start date, duration, and recurrence
4. Select monitors to apply maintenance window
5. Click **Save**

## 📈 Uptime Statistics

The module calculates comprehensive uptime statistics automatically using two cron jobs:

### Calculated Fields

- **Total Up Days**: Number of days the monitor was operational
- **Total Down Days**: Number of days the monitor was down
- **Total Up Time (Hours)**: Cumulative uptime in hours
- **Total Down Time (Hours)**: Cumulative downtime in hours
- **Calculated Uptime %**: Precise uptime percentage based on actual monitoring data
- **Approx Uptime %**: Approximate uptime from UptimeRobot API
- **Last Uptime Calculation**: Timestamp of last calculation

### How Statistics Are Calculated

1. **Sync Cron Job** (every 10 minutes):
   - Fetches latest data from UptimeRobot API
   - Updates monitor status, response times, and uptime ratio
   - Triggers uptime statistics calculation after sync

2. **Statistics Cron Job** (every 30 minutes):
   - Calculates total monitored time since creation
   - Computes up/down time based on current status and API data
   - Calculates up/down days (24-hour periods)
   - Updates percentage calculations
   - Logs results for tracking

### Viewing Statistics

In any monitor form view, go to the **Statistics** tab to see:
- Current uptime ratio from API
- Calculated uptime percentage
- Total up/down days and hours
- Last incident information
- Response time trends

## 🔌 API Integration

### UptimeRobot v3 API

The module uses UptimeRobot v3 REST API with Bearer token authentication:

- **Base URL**: `https://api.uptimerobot.com/v3/`
- **Authentication**: Bearer token (API key)
- **Endpoints Used**:
  - `GET /monitors` - List all monitors
  - `GET /monitors/{id}` - Get monitor details
  - `POST /monitors` - Create monitor
  - `PATCH /monitors/{id}` - Update monitor
  - `DELETE /monitors/{id}` - Delete monitor
  - `POST /monitors/{id}/reset` - Reset monitor stats
  - `GET /psps` - List public status pages
  - `GET /maintenance-windows` - List maintenance windows
  - `GET /integrations` - List integrations
  - `GET /user/alert-contacts` - List alert contacts
  - `GET /user/me` - Get user info (for testing)

### API Rate Limits

- Free Plan: 10 requests per second
- Pro Plan: Higher limits
- The module respects rate limits with proper error handling

## ⏰ Cron Jobs

The module includes two automated cron jobs:

### 1. Sync Monitors (Every 10 minutes)

```python
model.cron_sync_all_monitors()
```

- Fetches all monitors from UptimeRobot API
- Updates status, response times, and statistics
- Handles pagination for large monitor lists
- Calculates uptime statistics after sync
- Can be manually triggered from Settings

### 2. Calculate Uptime Statistics (Every 30 minutes)

```python
model.cron_calculate_uptime_statistics()
```

- Calculates comprehensive uptime statistics
- Updates total up/down days and hours
- Computes uptime percentages
- Processes all active monitors
- Logs calculation results

### Customizing Cron Jobs

To change cron job intervals:

1. Go to **Settings** → **Technical** → **Automation** → **Scheduled Actions**
2. Find the cron job:
   - "Uptime Monitor: Sync Monitors"
   - "Uptime Monitor: Calculate Uptime Statistics"
3. Edit **Interval Number** and **Interval Type**
4. Click **Save**

**Note**: Sync interval minimum is 10 minutes as per UptimeRobot API best practices.

## 🔒 Security

### Access Rights

The module implements role-based access control:

- **User Role** (`group_uptime_monitor_user`):
  - Read-only access to all monitors
  - View dashboards and reports
  - Receive notifications

- **Manager Role** (`group_uptime_monitor_manager`):
  - Full CRUD access to monitors
  - Configure API settings
  - Manage integrations and contacts
  - Create and delete monitors in UptimeRobot

### API Key Security

- API keys are stored in `ir.config_parameter` (system parameters)
- Keys are only accessible to system administrators
- API key field is password-protected in UI
- Never commit API keys to version control

### Best Practices

1. Use separate API keys for different environments (dev, staging, production)
2. Regularly rotate API keys
3. Restrict monitor access using record rules if needed
4. Enable two-factor authentication on UptimeRobot account
5. Use HTTPS for all monitor URLs

## 🐛 Troubleshooting

### Connection Issues

**Problem**: "Failed to connect to UptimeRobot API"

**Solutions**:
1. Verify API key is correct (no extra spaces)
2. Check internet connectivity from Odoo server
3. Verify UptimeRobot API is not down
4. Check firewall rules allow outbound HTTPS to uptimerobot.com

### Sync Issues

**Problem**: Monitors not syncing

**Solutions**:
1. Check cron job is active in Scheduled Actions
2. Verify monitors have `uptimerobot_id` field populated
3. Check Odoo logs for error messages
4. Manually trigger sync from Settings

### Notification Issues

**Problem**: Not receiving notifications

**Solutions**:
1. Verify "Notify When Down" is enabled on monitor
2. Check users are selected in "Notify Users" field
3. Verify user has valid partner email
4. Check mail server configuration in Odoo

### Statistics Not Calculating

**Problem**: Uptime statistics showing zero

**Solutions**:
1. Ensure monitor has `create_datetime` and `current_state_duration`
2. Check "Calculate Uptime Statistics" cron job is active
3. Verify monitor has been synced at least once
4. Check logs for calculation errors

### Performance Issues

**Problem**: Dashboard loading slowly

**Solutions**:
1. Limit number of monitors displayed
2. Increase cron job intervals if system is under load
3. Optimize database with regular maintenance
4. Consider upgrading server resources

## 🤝 Contributing

Contributions are welcome! Here's how you can help:

1. **Report Bugs**: Open an issue with detailed reproduction steps
2. **Suggest Features**: Open an issue with your feature request
3. **Submit Pull Requests**:
   - Fork the repository
   - Create a feature branch
   - Make your changes
   - Test thoroughly
   - Submit a pull request with clear description

### Development Setup

```bash
# Clone the repository
git clone <repository-url>
cd uptime_monitor

# Install in development mode
pip install -e .

# Run tests (if available)
python -m pytest tests/
```

## 📄 License

This module is licensed under the **LGPL-3** (GNU Lesser General Public License v3.0).

You are free to:
- Use commercially
- Modify
- Distribute
- Use privately

Under the conditions:
- Disclose source
- License and copyright notice
- Same license
- State changes

See [LICENSE](LICENSE) file for full details.

## 🙏 Credits

### Dependencies

- [Odoo](https://www.odoo.com) - Open Source ERP Platform
- [UptimeRobot](https://uptimerobot.com) - Website Monitoring Service
- [OWL Framework](https://github.com/odoo/owl) - Odoo Web Library for UI components

### Maintainers

This module is developed and maintained by **DOT BD SOLUTIONS LIMITED**.

### Developer

**Rafiur Rahman Rafit**
Senior Odoo Developer
DOT BD SOLUTIONS LIMITED

## 📞 Support

For issues, questions, or contributions:

### 🏢 Company Information
**DOT BD SOLUTIONS LIMITED**
57, SEL Trident Tower
Naya Paltan, Dhaka-1000
Bangladesh

### 📱 Contact Us
- **Phone**: +880 9617171533
- **Email**: info@dotbdsolutions.com
- **Website**: [dotbdsolutions.com](https://dotbdsolutions.com)
- **YouTube**: [@DotBdSolutionsLimited](https://www.youtube.com/@DotBdSolutionsLimited)

### 🐛 Report Issues
- Create an issue on the Odoo Apps Store
- Or contact us directly via email

## 🗓️ Changelog

### Version 18.0.1.0.0 (2025-01-06)

#### Added
- Initial release for Odoo 18.0
- UptimeRobot v3 API integration
- Multi-protocol monitoring (HTTP, Ping, Port, Keyword)
- Real-time OWL dashboard
- Public status pages management
- Maintenance windows scheduling
- Alert contacts and integrations
- Comprehensive uptime statistics calculation
- Automated cron jobs for sync and statistics
- SSL certificate monitoring
- Smart notifications system
- Role-based access control
- Responsive UI with Bootstrap styling

#### Changed
- Updated to use UptimeRobot v3 API (from v2)
- Improved performance with pagination support
- Enhanced error handling and logging

#### Fixed
- Uptime percentage calculation accuracy
- Statistics calculation for long-running monitors
- API rate limiting handling

---

<div align="center">

**Made with ❤️ for the Bangladeshi e-commerce ecosystem**

### Developed by DOT BD SOLUTIONS LIMITED

📍 57, SEL Trident Tower, Naya Paltan, Dhaka-1000, Bangladesh
📞 +880 9617171533 | 📧 info@dotbdsolutions.com
🌐 [dotbdsolutions.com](https://dotbdsolutions.com) | 📺 [@DotBdSolutionsLimited](https://www.youtube.com/@DotBdSolutionsLimited)

**Developer:** Rafiur Rahman Rafit

---

*Empowering businesses with reliable monitoring solutions*

</div>
