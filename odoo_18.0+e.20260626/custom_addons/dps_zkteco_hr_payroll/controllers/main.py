# -*- coding: utf-8 -*-
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2024 DOTSPRIME SYSTEM LLP
#    Email : sales@dotsprime.com / dotsprime@gmail.com
########################################################

from odoo import http
from odoo.http import request
from werkzeug.wrappers import Response
import time
from datetime import datetime


class ZKTecoController(http.Controller):
    """
    Controller for ZKTeco biometric device integration.
    Handles communication between device and Odoo:
    - Device connectivity and configuration
    - Receiving logs (attendance & operation)
    - Command dispatch and response
    """
    def generate_zkteco_op_bid_logs(self, raw_data, device_id, opStamp):
        dict = {
            'device_id': device_id.id,
            'opStamp': opStamp,
            'log_text': raw_data

        }
        env = request.env(user=1)  # SUPERUSER CONTEXT (ADMIN)
        env['device.operation.stamplogs'].create(dict)

        # request.env['device.operation.stamplogs'].sudo().create(dict)

    def generate_zkteco_slogs(self, raw_data, device_id, Stamp):
        dict = {
            'device_id': device_id.id,
            'stamp': Stamp,
            'log_text': raw_data,

        }
        env = request.env(user=1)
        env['device.stamp.logs'].sudo().create(dict)

    @http.route('/iclock/cdata', type='http', auth='public', methods=['GET'], csrf=False)
    def zkteco_cdata(self, **kwargs):
        """
        Handle ZKTeco device GET request (ADMS PUSH MODE)
        Each device must receive only *its own* Stamp and OpStamp.
        """

        sn = kwargs.get('SN')        # Serial number sent by the device
        options = kwargs.get('options')
        pushver = kwargs.get('pushver')
        language = kwargs.get('language')

        env = request.env(user=1)  # SUPERUSER to avoid access rights issues

        # Find the device configuration in Odoo
        device_id = env['zkteco.device.setting'].sudo().search([
            ('serial_number', '=', sn)
        ], limit=1)

        # Device not registered
        if not device_id:
            return Response("No matching device found. Ensure the device is properly registered.", 405)

        # Update device heartbeat + state
        device_id.sudo().write({
            'state': 'connected',
            'device_status': 'active',
            'last_seen': datetime.now(),
        })

        # Prepare TransTimes field (required by device)
        now = datetime.now()
        # Keep transfer window open for the full day.
        # Using current time as the end of the window can make some firmware skip old logs.
        formatted_time = "00:00;23:59"

        # ⛔ DO NOT fetch global stamp
        # ⛔ Fetch only this device’s logs (the main bug fix)
        last_op_log = env['device.operation.stamplogs'].sudo().search(
            [('device_id', '=', device_id.id)],
            limit=1, order='opStamp desc'
        )

        last_att_log = env['device.stamp.logs'].sudo().search(
            [('device_id', '=', device_id.id)],
            limit=1, order='stamp desc'
        )

        opStamp = last_op_log.opStamp if last_op_log else 0
        stamp = last_att_log.stamp if last_att_log else 0

        # If a manual ATTLOG recovery command is pending, force the device to resend attendance logs.
        # The import logic already skips duplicates, so this is safe.
        attendance_pending = env['zkteco.dcmmand'].sudo().search([
            ('device_id', '=', device_id.id),
            ('status', '=', 'pending'),
            ('name', 'in', ['ATTLOG', 'DATA UPDATE ATTLOG'])
        ], limit=1)
        if attendance_pending:
            stamp = 0

        # Build response to device
        response = (
            f"GET OPTION FROM: {sn}\n"
            f"Stamp={stamp}\n"
            f"OpStamp={opStamp}\n"
            f"ErrorDelay={device_id.error_delay}\n"
            f"Delay={device_id.delay}\n"
            f"TransTimes={formatted_time}\n"
            f"TransInterval={device_id.device_t_interval}\n"
            f"TransFlag=1111111111\n"
            f"Realtime=1\n"
            f"Encrypt=0\n"
        )

        print(f"[ZK ADMS] GET OPTION SN={sn} Stamp={stamp} OpStamp={opStamp} PendingATTLOG={bool(attendance_pending)}")
        return Response(response, 200)

    @http.route('/iclock/cdata', type='http', auth='none', methods=['POST'], csrf=False)
    def fetch_zketco_bid_datas(self, **kwargs):
        """
        Handle POST requests from ZKTeco biometric devices for log synchronization.
        """

        serial_number = kwargs.get('SN')  # Device Serial Number
        Stamp = kwargs.get('Stamp')
        OpStamp = kwargs.get('OpStamp')
        table = kwargs.get('table')  # Log type (OPERLOG or ATTLOG)
        stp_value = Stamp if Stamp else OpStamp

        # Decode raw POST body from device
        base_data = http.request.httprequest.data.decode('utf-8')

        print("\n\n=================== RAW POST BODY RECEIVED FROM DEVICE ===================")
        print(base_data)
        print("=========================================================================\n\n")

        env = request.env(user=1)

        device_id = env['zkteco.device.setting'].search([
            ('serial_number', '=', serial_number)
        ], limit=1)

        if not device_id:
            return Response("OK", 200)

        # ---------------------------------------------------------------
        # PROCESS OPERATION LOG
        # ---------------------------------------------------------------
        if table == "OPERLOG" and base_data.strip():
            # Save raw logs
            self.generate_zkteco_op_bid_logs(base_data, device_id, stp_value)

            print(f"========== Processing OPERLOG data from device {serial_number} ==========")

            for line in base_data.strip().split('\n'):
                if not line.strip():
                    continue

                # Extract first word for clarity (OPLOG, FP, FACE, USER, etc.)
                first_word = line.split()[0] if line.split() else "UNKNOWN"
                print(f">>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>> line starts with: {first_word} → {line}")

                # Process known types
                try:
                    if first_word == "OPLOG":
                        values = line.split()
                        device_id.create_oplog(values, stp_value)

                    elif first_word == "FP":
                        values = line.split()
                        device_id.action_create_device_user_fingerprint(values)

                    elif first_word == "USERPIC":
                        values = line.split()
                        device_id.action_create_device_user_picture(values)

                    elif first_word == "USER":
                        values = line.split()
                        device_id.action_create_employee_device_user(values)
                        device_id.action_create_device_user_card(values)

                    else:
                        print(f"[INFO] Unrecognized start type: '{first_word}', skipping line.")
                except Exception as e:
                    print(f"[ERROR] Failed processing OPERLOG item: {e}")

        # ---------------------------------------------------------------
        # PROCESS ATTENDANCE LOG
        # ---------------------------------------------------------------
        if table == "ATTLOG" and base_data.strip():
            # Save raw logs
            self.generate_zkteco_slogs(base_data, device_id, stp_value)

            try:
                device_id.action_create_device_zkteco_logs(base_data)
            except Exception as error:
                print(f"[ERROR] Failed to process ATTLOG: {error}")
                # Do NOT stop device, do NOT return error

            # ADMS instant attendance: convert the freshly stored punches into
            # hr.attendance right away (check-in/check-out, multi-shift aware)
            # instead of waiting for the daily calculation cron. Wrapped so a
            # conversion error never breaks the device's HTTP response.
            try:
                env['zkteco.calculation.wizard'].sudo().calculate_attendance()
            except Exception as calc_error:
                print(f"[ERROR] Instant attendance calculation failed: {calc_error}")

        return Response("OK", 200)

    @http.route('/iclock/getrequest', type='http', auth='public', methods=['GET'], csrf=False)
    def get_request(self, **kwargs):

        device_sn = kwargs.get('SN')
        env = request.env(user=1)

        device = env['zkteco.device.setting'].sudo().search([
            ('serial_number', '=', device_sn)
        ], limit=1)

        if not device:
            return Response("OK", 200)

        # Check for pending commands
        pending_cmd = env['zkteco.dcmmand'].sudo().search([
            ('device_id', '=', device.id),
            ('status', '=', 'pending')
        ], limit=1)

        if pending_cmd:
            print(f"[ZK ADMS] Sending command to SN={device_sn}: {pending_cmd.execution_log.strip()}")
            return Response(pending_cmd.execution_log, 200)

        return Response("OK", 200)

    @http.route('/iclock/devicecmd', type='http', auth='public', methods=['POST'], csrf=False)
    def zkteco_bid_operation_cmd(self, **kwargs):
        """
        Handle acknowledgment of executed commands from ZKTeco devices.
        """

        base_data = http.request.httprequest.data.decode('utf-8')
        print(f"[ZK ADMS] DEVICECMD BODY: {base_data}")

        serial_number = kwargs.get('SN')

        env = request.env(user=1)  # SUPERUSER CONTEXT (SAFE IN CONTROLLERS)

        device_id = env['zkteco.device.setting'].search([
            ('serial_number', '=', serial_number)
        ], limit=1)

        for line in base_data.split('\n'):
            if not line.strip():
                continue

            parameters = line.split('&')
            parameters_dictionary = {}
            for param in parameters:
                if param:
                    if "=" not in param:
                        continue
                    key, value = param.split("=", 1)
                    parameters_dictionary[key] = value

            if parameters_dictionary.get("CMD") in ["DATA", "CHECK"]:
                command_id = parameters_dictionary.get("ID")
                device_id.action_check_zkteco_device_command_revert_res(command_id)
        return Response("OK", 200)
