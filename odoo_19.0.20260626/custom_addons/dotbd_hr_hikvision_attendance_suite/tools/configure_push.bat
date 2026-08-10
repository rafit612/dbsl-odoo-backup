@echo off
rem ============================================================================
rem   Hikvision Event Push setup  --  Windows
rem   Dot BD Solutions Limited  ·  dotbd_hr_hikvision_attendance_suite
rem ============================================================================
rem
rem   WHAT THIS DOES
rem   --------------
rem   Tells your Hikvision attendance terminal where to send punches, so every
rem   scan arrives in Odoo the moment it happens instead of Odoo having to ask
rem   the device for them.
rem
rem   It writes ONE setting into the device: HTTP Listening (server address,
rem   port and URL). Nothing else on the device is touched. You can undo it at
rem   any time from the device's own web page.
rem
rem   WHY RUN THIS INSTEAD OF PRESSING THE BUTTON IN ODOO
rem   ---------------------------------------------------
rem   Odoo's "Configure Push on Device" button opens a connection FROM Odoo TO
rem   the device. That only works when the Odoo server sits on the same network
rem   as the device. If your Odoo is hosted online -- Odoo.sh, a VPS, any cloud
rem   -- it cannot see a device behind your office router, so the button will
rem   always fail. This script runs from a PC that IS on your network, so it
rem   can reach the device, and it tells the device to call the cloud Odoo.
rem
rem   WHAT YOU NEED
rem   -------------
rem   * Any Windows 10 or Windows 11 PC connected to the same network or Wi-Fi
rem     as the attendance device.
rem   * Nothing to install. Windows 10 (April 2018 update and later) and
rem     Windows 11 already include curl.exe, which is all this uses.
rem     No Python, no drivers, no Hikvision software.
rem
rem   HOW TO USE IT
rem   -------------
rem   Nothing to edit. Just DOUBLE-CLICK this file and answer the questions.
rem
rem   From a Command Prompt you can also run:
rem       configure_push.bat --check   read back what the device has now
rem       configure_push.bat --test    only check the login works
rem       configure_push.bat --time    read the device clock and timezone
rem
rem   You need any Windows 10 or 11 PC on the same network or Wi-Fi as the
rem   device. Nothing to install: curl.exe ships with Windows 10 (April 2018
rem   update) and Windows 11.
rem
rem   WHAT SUCCESS LOOKS LIKE
rem   -----------------------
rem       [OK] Device accepted the settings.
rem
rem   Then walk to the device and punch once. In Odoo, on the device form, the
rem   "Last Pushed Event" field should update within a few seconds.
rem
rem ============================================================================


setlocal enabledelayedexpansion
set "ISAPI_PATH=/ISAPI/Event/notification/httpHosts/1"
set "CURL_TLS="
if /I "%DEVICE_HTTPS%"=="yes" (
  set "DEVICE_URL=https://%DEVICE_IP%:%DEVICE_PORT%"
  set "CURL_TLS=-k"
) else (
  set "DEVICE_URL=http://%DEVICE_IP%:%DEVICE_PORT%"
)
set "BODYFILE=%TEMP%\hikvision_push_body.xml"
set "OUTFILE=%TEMP%\hikvision_push_reply.txt"
set "INFOFILE=%TEMP%\hikvision_push_info.xml"
set "TIMEFILE=%TEMP%\hikvision_push_time.xml"
set "MODE=%~1"
if "%MODE%"=="" set "MODE=apply"

echo.
echo ===========================================================
echo  Hikvision Event Push setup
echo ===========================================================
echo.
echo Answer the questions below. Press Enter to accept a [default].
echo.
echo -- The attendance device --------------------------------
echo    The IP is on the device screen under Settings - Network,
echo    and on the device form in Odoo.

:askip
set "DEVICE_IP="
set /p "DEVICE_IP=  Device IP address: "
if not defined DEVICE_IP (
  echo       That one cannot be left empty.
  goto :askip
)

set "DEVICE_PORT="
set /p "DEVICE_PORT=  Device web port [80]: "
if not defined DEVICE_PORT set "DEVICE_PORT=80"

rem 443 almost always means TLS, so default the answer from the port -- but
rem still ask, because a device can serve HTTPS on any port.
set "HTTPS_DEFAULT=no"
if "%DEVICE_PORT%"=="443" set "HTTPS_DEFAULT=yes"
:askhttps
set "DEVICE_HTTPS="
set /p "DEVICE_HTTPS=  Is the device's own web page https:// (yes/no) [%HTTPS_DEFAULT%]: "
if not defined DEVICE_HTTPS set "DEVICE_HTTPS=%HTTPS_DEFAULT%"
if /I "%DEVICE_HTTPS%"=="y"   set "DEVICE_HTTPS=yes"
if /I "%DEVICE_HTTPS%"=="n"   set "DEVICE_HTTPS=no"
if /I not "%DEVICE_HTTPS%"=="yes" if /I not "%DEVICE_HTTPS%"=="no" (
  echo       Please answer yes or no.
  goto :askhttps
)

set "DEVICE_USER="
set /p "DEVICE_USER=  Device username [admin]: "
if not defined DEVICE_USER set "DEVICE_USER=admin"

echo    This is the device WEB password -- not a numeric communication
echo    key, and not your Odoo password.
echo    Command Prompt cannot hide typing, so it will be visible.
:askpass
set "DEVICE_PASS="
set /p "DEVICE_PASS=  Device password: "
if not defined DEVICE_PASS (
  echo       The password cannot be empty.
  goto :askpass
)

set "CURL_TLS="
if /I "%DEVICE_HTTPS%"=="yes" (
  set "DEVICE_URL=https://%DEVICE_IP%:%DEVICE_PORT%"
  rem Terminals ship a self-signed certificate whose subject is
  rem "tmp_comm.cert" and can never match an IP, so the check has to be
  rem skipped. Safe here: your own device on your own network.
  set "CURL_TLS=-k"
) else (
  set "DEVICE_URL=http://%DEVICE_IP%:%DEVICE_PORT%"
)

if not "%MODE%"=="apply" goto :haveodoo

echo.
echo -- Your Odoo --------------------------------------------
echo    Paste the whole address, exactly as Odoo shows it in the
echo    "Listening Endpoint" field on the device form:
echo        https://mycompany.odoo.com/hikvision/event/mydatabase
echo        http://192.168.1.50:8069/hikvision/event/mydatabase
echo    It must be an address the DEVICE can reach -- never localhost.
:askep
set "ODOO_ENDPOINT="
set /p "ODOO_ENDPOINT=  Odoo listening endpoint: "
if not defined ODOO_ENDPOINT (
  echo       That one cannot be left empty.
  goto :askep
)

rem Split the URL rather than asking five separate questions: fewer chances to
rem get one subtly wrong, and Odoo prints exactly this string for you.
set "ODOO_PROTOCOL="
set "REST="
echo %ODOO_ENDPOINT%| findstr /B /I /C:"https://" >nul && (
  set "ODOO_PROTOCOL=HTTPS"
  set "REST=!ODOO_ENDPOINT:~8!"
)
if not defined ODOO_PROTOCOL echo %ODOO_ENDPOINT%| findstr /B /I /C:"http://" >nul && (
  set "ODOO_PROTOCOL=HTTP"
  set "REST=!ODOO_ENDPOINT:~7!"
)
if not defined ODOO_PROTOCOL (
  echo.
  echo [X] The endpoint must start with http:// or https://
  echo     You gave: %ODOO_ENDPOINT%
  goto :stop
)

rem Everything before the first / is host[:port]; the rest is the path.
for /f "tokens=1* delims=/" %%A in ("!REST!") do (
  set "HOSTPORT=%%A"
  set "ODOO_PATH=/%%B"
)
if "!ODOO_PATH!"=="/" set "ODOO_PATH="
if not defined ODOO_PATH (
  echo.
  echo [X] That endpoint has no path.
  echo     It must end with /hikvision/event/YOUR_DATABASE_NAME -- copy the
  echo     whole "Listening Endpoint" from Odoo, not just the server address.
  goto :stop
)

set "ODOO_HOST=!HOSTPORT!"
set "ODOO_PORT="
echo !HOSTPORT!| findstr /C:":" >nul && (
  for /f "tokens=1,2 delims=:" %%A in ("!HOSTPORT!") do (
    set "ODOO_HOST=%%A"
    set "ODOO_PORT=%%B"
  )
)
if not defined ODOO_PORT (
  if /I "%ODOO_PROTOCOL%"=="HTTPS" ( set "ODOO_PORT=443" ) else ( set "ODOO_PORT=80" )
)

if /I "!ODOO_HOST!"=="localhost"  goto :badhost
if     "!ODOO_HOST!"=="127.0.0.1" goto :badhost
if not defined ODOO_HOST          goto :badhost
goto :hostok
:badhost
echo.
echo [X] Odoo host is "!ODOO_HOST!".
echo     That means "this machine" to whoever asks, so the device would
echo     call its own web server. Use the Odoo server's LAN IP address or
echo     its public domain name.
goto :stop
:hostok

rem The device keeps the address in <ipAddress> for a literal IP and in
rem <hostName> for a domain, and rejects the wrong one with badXmlContent.
rem Work it out rather than asking -- nobody gets this right from a prompt.
echo !ODOO_HOST!| findstr /R /C:"^[0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*$" >nul
if errorlevel 1 (
  set "ODOO_ADDRESSING=hostname"
  set "HOST_TAG=hostName"
) else (
  set "ODOO_ADDRESSING=ipaddress"
  set "HOST_TAG=ipAddress"
  if /I "%ODOO_PROTOCOL%"=="HTTPS" (
    echo.
    echo [X] HTTPS cannot be used with a bare IP address -- the device
    echo     refuses it, because no certificate can match an IP. Use a
    echo     domain name, or an http:// endpoint.
    goto :stop
  )
)

:haveodoo
echo.
echo -- Confirm ----------------------------------------------
echo   Device : !DEVICE_URL!   ^(user %DEVICE_USER%^)
if "%MODE%"=="apply" (
  echo   Odoo   : %ODOO_PROTOCOL%://!ODOO_HOST!:!ODOO_PORT!!ODOO_PATH!
  echo   Address type sent to the device: !ODOO_ADDRESSING!
)
echo.
if "%MODE%"=="apply" (
  set "CONFIRM="
  set /p "CONFIRM=  Write these settings to the device now (yes/no) [yes]: "
  if not defined CONFIRM set "CONFIRM=yes"
  if /I not "!CONFIRM!"=="yes" if /I not "!CONFIRM!"=="y" (
    echo.
    echo Cancelled. Nothing was sent to the device.
    goto :stop
  )
)
echo.

echo.
rem --- Branch on mode ---------------------------------------------------------

if "%MODE%"=="--time"  goto :time
if "%MODE%"=="--test"  goto :test
if "%MODE%"=="--check" goto :check
goto :apply


:time
echo Reading the device clock...
call :odoovalues
goto :stop


rem Prints the two values that must be typed into Odoo by hand in a Push-only
rem setup: the MAC address and the device clock's UTC offset.
rem
rem Delayed expansion is switched on only inside here. Hikvision returns the
rem whole document on ONE line, so the tags cannot be picked out with
rem "tokens=N delims=<>" -- that would just return the first element of the
rem document. Instead the file is slurped into a variable and each value is
rem cut out with !VAR:*<tag>=! (drop everything through the opening tag) and
rem then a for/f on "delims=<" (keep everything up to the closing tag).
rem Everything is printed in here too, so nothing has to survive endlocal.
:odoovalues
setlocal enabledelayedexpansion

curl.exe --digest -u "%DEVICE_USER%:%DEVICE_PASS%" %CURL_TLS% -sS --max-time 20 "%DEVICE_URL%/ISAPI/System/deviceInfo" > "%INFOFILE%" 2>&1
curl.exe --digest -u "%DEVICE_USER%:%DEVICE_PASS%" %CURL_TLS% -sS --max-time 20 "%DEVICE_URL%/ISAPI/System/time" > "%TIMEFILE%" 2>&1

set "XML="
for /f "usebackq delims=" %%A in ("%INFOFILE%") do set "XML=!XML!%%A"
set "MACADDR="
if not "!XML!"=="!XML:<macAddress>=!" (
  set "CUT=!XML:*<macAddress>=!"
  for /f "delims=<" %%B in ("!CUT!") do set "MACADDR=%%B"
)

set "XML="
for /f "usebackq delims=" %%A in ("%TIMEFILE%") do set "XML=!XML!%%A"
set "LOCALTIME="
set "TZSTRING="
if not "!XML!"=="!XML:<localTime>=!" (
  set "CUT=!XML:*<localTime>=!"
  for /f "delims=<" %%B in ("!CUT!") do set "LOCALTIME=%%B"
)
if not "!XML!"=="!XML:<timeZone>=!" (
  set "CUT=!XML:*<timeZone>=!"
  for /f "delims=<" %%B in ("!CUT!") do set "TZSTRING=%%B"
)

rem localTime looks like 2026-07-28T00:55:39+08:00. The offset on the tail is
rem what the device stamps on its punches, so that is the one Odoo needs.
set "UTCOFF="
if defined LOCALTIME (
  set "TAIL=!LOCALTIME:~-6!"
  set "SIGN=!TAIL:~0,1!"
  set "OH=!TAIL:~1,2!"
  set "OM=!TAIL:~4,2!"
  if "!SIGN!"=="+" call :mkoffset
  if "!SIGN!"=="-" call :mkoffset
)

if not defined MACADDR   set "MACADDR=<could not read>"
if not defined LOCALTIME set "LOCALTIME=<unknown>"
if not defined TZSTRING  set "TZSTRING=<unknown>"
if not defined UTCOFF    set "UTCOFF=<could not read>"

echo.
echo ====================================================================
echo  COPY THESE TWO VALUES INTO ODOO
echo ====================================================================
echo.
echo   MAC Address . . . . . !MACADDR!
echo       Odoo matches an incoming punch to a device by MAC first.
echo       Device form -^> "MAC Address" field.
echo.
echo   Device UTC Offset . . !UTCOFF!
echo       Device clock reads : !LOCALTIME!
echo       Device timezone    : !TZSTRING!
echo       Hikvision inverts the sign, so "CST-8:00:00" means GMT+8.
echo       Device form -^> "Device UTC Offset (Hours)" field.
echo       Only used for punches that arrive without an offset, but for
echo       those it decides the hour they land on.
echo.
echo   Check the clock itself is right too, not just the timezone --
echo   no timezone setting can fix a device whose actual time is wrong.
echo ====================================================================
endlocal
exit /b


rem Turns SIGN/OH/OM into UTCOFF. Called from inside :odoovalues, so it shares
rem that scope. Leading zeros are stripped first: set /a reads 08 as octal and
rem fails on it.
:mkoffset
if "!OH:~0,1!"=="0" set "OH=!OH:~1!"
if "!OM:~0,1!"=="0" set "OM=!OM:~1!"
if "!OH!"=="" set "OH=0"
if "!OM!"=="" set "OM=0"
set /a "OHN=!OH!" >nul 2>&1
set /a "OMN=!OM!" >nul 2>&1
if "!OMN!"=="0"  set "UTCOFF=!SIGN!!OHN!"     & exit /b
if "!OMN!"=="15" set "UTCOFF=!SIGN!!OHN!.25"  & exit /b
if "!OMN!"=="30" set "UTCOFF=!SIGN!!OHN!.5"   & exit /b
if "!OMN!"=="45" set "UTCOFF=!SIGN!!OHN!.75"  & exit /b
set "UTCOFF=!SIGN!!OHN! hours !OMN! minutes"
exit /b


:test
echo Checking the device login...
curl.exe --digest -u "%DEVICE_USER%:%DEVICE_PASS%" %CURL_TLS% -sS --max-time 20 -w "\nHTTPSTATUS:%%{http_code}\n" "%DEVICE_URL%/ISAPI/System/deviceInfo" > "%OUTFILE%" 2>&1
findstr /C:"<model>" "%OUTFILE%" >nul
if errorlevel 1 (
  echo [X] Could not read the device information.
  call :diagnose
  goto :showraw
)
echo [OK] Connected to the device. It reports:
findstr /C:"<model>" "%OUTFILE%"
findstr /C:"<firmwareVersion>" "%OUTFILE%"
call :odoovalues
goto :stop


:check
echo Reading the current HTTP Listening settings...
curl.exe --digest -u "%DEVICE_USER%:%DEVICE_PASS%" %CURL_TLS% -sS --max-time 20 -w "\nHTTPSTATUS:%%{http_code}\n" "%DEVICE_URL%/ISAPI/Event/notification/httpHosts" > "%OUTFILE%" 2>&1
findstr /C:"HttpHostNotification" "%OUTFILE%" >nul
if errorlevel 1 (
  echo [X] Could not read the settings.
  call :diagnose
  goto :showraw
)
echo [OK] The device currently has:
echo.
type "%OUTFILE%"
goto :stop


:apply
rem Build the payload in a file. Writing it to a file rather than passing it on
rem the command line avoids Command Prompt's quoting rules mangling the XML.
> "%BODYFILE%" echo ^<?xml version="1.0" encoding="UTF-8"?^>^<HttpHostNotification version="2.0" xmlns="http://www.isapi.org/ver20/XMLSchema"^>^<id^>1^</id^>^<url^>%ODOO_PATH%^</url^>^<protocolType^>%ODOO_PROTOCOL%^</protocolType^>^<parameterFormatType^>XML^</parameterFormatType^>^<addressingFormatType^>%ODOO_ADDRESSING%^</addressingFormatType^>^<%HOST_TAG%^>%ODOO_HOST%^</%HOST_TAG%^>^<portNo^>%ODOO_PORT%^</portNo^>^<httpAuthenticationMethod^>none^</httpAuthenticationMethod^>^</HttpHostNotification^>

echo Writing the settings into the device...
curl.exe --digest -u "%DEVICE_USER%:%DEVICE_PASS%" %CURL_TLS% -sS --max-time 20 -w "\nHTTPSTATUS:%%{http_code}\n" -X PUT "%DEVICE_URL%%ISAPI_PATH%" -H "Content-Type: application/xml" --data-binary @"%BODYFILE%" > "%OUTFILE%" 2>&1

rem A Hikvision device answers HTTP 200 even when it refuses the request, and
rem puts the real outcome in the body -- so always read the body.
findstr /C:"<statusString>OK</statusString>" "%OUTFILE%" >nul
if errorlevel 1 (
  echo.
  echo [X] The device did not accept the settings.
  call :diagnose
  goto :showraw
)

echo.
echo [OK] Device accepted the settings.
call :odoovalues
echo.
echo Now go and punch once on the device.
echo In Odoo, open the device form -- "Last Pushed Event" should update within
echo a few seconds. If it does not, your Odoo server is not reachable at
echo %ODOO_PROTOCOL%://%ODOO_HOST%:%ODOO_PORT% from the device network;
echo check firewalls and port forwarding.
goto :stop


:diagnose
findstr /C:"HTTPSTATUS:401" "%OUTFILE%" >nul && (
  echo     The device refused the login.
  echo     Check DEVICE_USER and DEVICE_PASS. Hikvision locks the account for
  echo     a few minutes after several wrong tries -- if you are sure the
  echo     password is right, wait 5 minutes and try again.
)
findstr /C:"Failed to connect" "%OUTFILE%" >nul && goto :diag_net
findstr /C:"Connection refused" "%OUTFILE%" >nul && goto :diag_net
findstr /C:"timed out" "%OUTFILE%" >nul && goto :diag_net
goto :diag_xml
:diag_net
echo     This PC cannot reach the device at %DEVICE_URL%.
echo     - Is DEVICE_IP correct? Check it on the device screen under
echo       Settings - Network.
echo     - Is this PC on the same network or Wi-Fi as the device?
echo     - Many guest Wi-Fi networks block device-to-device traffic. Try a
echo       wired connection or the main Wi-Fi.
:diag_xml
findstr /C:"certificate subject name" "%OUTFILE%" >nul && (
  echo     The device's certificate could not be verified.
  echo     Set DEVICE_HTTPS=yes in the settings block -- that adds curl's -k,
  echo     which skips the check. Hikvision terminals ship a self-signed
  echo     certificate that can never match an IP address.
)
findstr /C:"wrong version number" "%OUTFILE%" >nul && (
  echo     Protocol mismatch: an HTTP port being spoken to over HTTPS, or the
  echo     reverse. Flip DEVICE_HTTPS and check DEVICE_PORT ^(80 is normally
  echo     http, 443 https^).
)
findstr /C:"badXmlContent" "%OUTFILE%" >nul && (
  echo     The device rejected the address format. Almost always this means
  echo     ODOO_ADDRESSING does not match ODOO_HOST -- use ipaddress for
  echo     192.168.x.x, hostname for a domain name.
)
findstr /C:"notSupport" "%OUTFILE%" >nul && (
  echo     This device firmware does not support HTTP Listening.
  echo     Use Direct ^(ISAPI^) connection mode in Odoo instead.
)
exit /b


:showraw
echo.
echo Raw reply from the device:
echo ---------------------------------------------------------------------
type "%OUTFILE%"
echo.
echo ---------------------------------------------------------------------
echo Send the lines above to support@dotbdsolutions.com and we will tell you
echo what to change.


:stop
echo.
if exist "%BODYFILE%" del "%BODYFILE%" >nul 2>&1
if exist "%INFOFILE%" del "%INFOFILE%" >nul 2>&1
if exist "%TIMEFILE%" del "%TIMEFILE%" >nul 2>&1
pause
endlocal
