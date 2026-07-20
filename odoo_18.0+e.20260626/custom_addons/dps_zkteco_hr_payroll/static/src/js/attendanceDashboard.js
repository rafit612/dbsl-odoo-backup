/** @odoo-module */
import { registry } from '@web/core/registry';
import { useService } from "@web/core/utils/hooks";
const { Component, onWillStart, onMounted, onRendered, useState } = owl
import { rpc } from "@web/core/network/rpc";
import { _t } from "@web/core/l10n/translation";
import { loadJS } from "@web/core/assets";
import { useRef } from "@odoo/owl";

export class AttendanceDashboard extends Component {
    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
        this.notification = useService("notification");

        this.rpc = this.env.services.rpc;
        this.state = useState({
            employee_list: { value: [{}] },
            leave_summary : [],
            days: { value: 0 },
            user_name: { value: 'User Image' },
            user_img: { value: 'User Name' },
            requestData : {},
            rowsPerPage : 10,
            currentPage : 1,
            all_employee_data : [],
            all_present : [],
            all_absent : [],
            on_leave : [],
            late_checkin : [],

        })

                       
        onWillStart(this.onWillStart);
        onMounted(this.onMounted);
    }

    

    async onWillStart() {
        await this.getCardData()
        await this.getUserDetail()
        await this.getGreetings()
        await loadJS("https://cdnjs.cloudflare.com/ajax/libs/html2pdf.js/0.10.1/html2pdf.bundle.min.js")
        
    }

    async onMounted() {
        await this.renderAttendanceDashboardFilter();
        await this.getAttendanceData();
        this.getLeaveDetail({}, this.state.rowsPerPage, this.state.currentPage)
        document.querySelector('#excel_download_btn')?.addEventListener('click', () => this._downloadExcelReport());
        document.querySelector('#pdf_download_btn')?.addEventListener('click', () => this._printReport());
        document.querySelector('#send_email_btn')?.addEventListener('click', () => this._sendEmailReport());
    }

    getUserDetail() {
        var self = this;
        rpc('/attn/user_detail').then(function (response) {
            self.state.user_name.value = response['user_name']
            self.state.user_img.value = response['user_img']
        });
    }

    getAttendanceData(requestData) {
        var self = this;
        const data = [];
        var request = {}
        if (requestData) {
            request = requestData;
            console.log(request);
        }
        rpc('/employee/attendance', { 'request': request }).then(function (response) {
            self.state.employee_list.value = response[0]
            self.state.days.value = response[1].days
            self.prepareRoomCalender()
        })
        
    }

    getDayName(day, month, year) {
        console.log("called");
        const days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
        const date = new Date(parseInt(year), parseInt(month), day);
        const dayIndex = date.getDay();
        const dayName = days[dayIndex];
        return dayName
    }

    _downloadExcelReport() {
        const filter = this.state.requestData;
        const query = new URLSearchParams(filter).toString();
        window.open('/attendance/report/download?' + query, '_blank');
    }

    _printReport() {
        const attendanceId = this.state.selectedAttendanceId; 
        if (!attendanceId) {
            alert("Please select an employee first.");
            return;
        }
        const url = `/dashboard/attendance/${attendanceId}?report_type=pdf`;
        window.open(url, '_blank');
    }

    _sendEmailReport() {
        const filters = this.state.requestData;  
        const self = this;
        rpc('/send_attendance_email', {
            data: {},  
            ...filters  
        }).then(response => {
            
            if (response.success) {
                self.notification.add("Attendance report sent successfully.", {
                    type: "success",
                });
            } else {
                self.notification.add("Failed to send attendance report. "+ (response.message || "Unknown error occurred."), {
                    type: "danger",
                });
            }
        }).catch(error => {
            self.notification.add("Something went wrong, while sending email.", {
                type: "danger",
            });
        });
    }
    
      
    action_all_employees(e) {
        e.stopPropagation();
        e.preventDefault();
        var options = {
            on_reverse_breadcrumb: this.on_reverse_breadcrumb,
        };
        var rec_id = e.currentTarget.getAttribute('rec-id');
        var action = e.currentTarget.id || false;
        var title_name = ' ';
        var domain = false;
        if (action == 'all_employee_data1')
        {
            domain = [["id", "in", this.state.all_employee_data]];
            title_name = 'All Employees'
        }
        else if (action == 'all_present1')
        {
            domain = [["id", "in", this.state.all_present]];
            title_name = 'Total Present'
        }
        else if (action == 'all_absent1')
        {
            domain = [["id", "in", this.state.all_absent]];
            title_name = 'Total Absent'
        }
        else if (action == 'on_leave1')
        {
            domain = [["id", "in", this.state.on_leave]];
            title_name = 'On Leave'
        }
        else if (action == 'late_checkin1')
        {
            domain = [["id", "in", this.state.late_checkin]];
            title_name = 'Late CheckIn'
        }
        
        else if (rec_id != 'undefined') {
            domain = [["id", "=", rec_id]]
        }
        this.action.doAction({
            name: _t(title_name),
            type: 'ir.actions.act_window',
            res_model: 'hr.employee',
            domain: domain,
            view_mode: 'list,form',
            views: [
                [false, 'list'],
                [false, 'form']
            ],
            target: 'current'
        }, options)
    }

    async getCardData(){
        var self = this;
            const result = await rpc('/get/attendance/tiles/data');
            self.state.all_employee_data=result['all_employee_data']
            self.state.all_present=result['all_present']
            self.state.all_absent=result['all_absent']
            self.state.on_leave=result['on_leave']
            self.state.late_checkin=result['late_checkin']
            
        return result;
    }

    getInitials(name) {
        return name
          ? name
              .split(" ")
              .map((word) => word.charAt(0).toUpperCase())
              .join("")
              .slice(0, 2)
          : "";
      }
      

    async prepareRoomCalender() {
        var self = this;
        var thead = document.querySelector("#attendanceCalender thead");
        var tbody = document.querySelector("#attendanceCalender tbody");
        if (!thead || !tbody) {
            console.warn("thead or tbody missing!");
            return;
        }
        thead.innerHTML = ' ';
        tbody.innerHTML = ' ';
        
        var tr = document.createElement('tr')
        var month = document.querySelector("#month_selection").value
        var year = document.querySelector('#year_selection').value

        
        var days = self.state.days.value
        const employee_data = this.state.employee_list.value

        for (var i = 0; i <= days + 5; i++) {
            let th = document.createElement('th')
            if (i == 0) {
                th.style = "width:130px; background: #E0dfdf; border:1px solid #525252; text-align:center;  position: sticky; top: 0; z-index: 1;"
                th.textContent = "Employees"
            } else if (i == days + 1) {
                th.style = "background: #e2ebb9; height:35px; border:1px solid #525252; text-align:center;  position: sticky; top: 0; z-index: 1;"
                th.innerHTML = "&nbsp;P&nbsp;";
            } else if (i == days + 2) {
                th.style = "background: #ffc9c4; height:35px; border:1px solid #525252; text-align:center;  position: sticky; top: 0; z-index: 1;"
                th.innerHTML = "&nbsp;A&nbsp;";
            } else if (i == days + 3) {
                th.style = "background: #ffe4b8; height:35px; border:1px solid #525252; text-align:center;  position: sticky; top: 0; z-index: 1;"
                th.innerHTML = "&nbsp;L&nbsp;";
            } else if (i == days + 4) {
                th.style = "background: #e0dfdc; height:35px; border:1px solid #525252; text-align:center;  position: sticky; top: 0;z-index: 1;"
                th.innerHTML = "&nbsp;W&nbsp;";
            } else if (i == days + 5) {
                th.style = "background:#bfd2ff; height:35px; border:1px solid #525252; text-align:center;  position: sticky; top: 0;z-index: 1;"
                th.innerHTML = "&nbsp;H&nbsp;";
            } else {
                var day = this.getDayName(i, month, year)
                th.style = "background: #Eeeeee; height:35px; border:1px solid #525252; text-align:center;  position: sticky; top: 0;z-index: 1;"
                th.innerHTML = day + "<br>" + i;
            }
            tr.appendChild(th)
        }
        thead.appendChild(tr)

        

        
       

        for (var i = 0; i < employee_data.length; i++) {
            var tr = document.createElement('tr');
            tr.style = "height:50px;";
            for (var j = 0; j <= days + 5; j++) {
                var td = document.createElement('td');
                if (j === 0) {
                    td.style = "width:180px; border:1px solid #525252; padding-left:5px;";
                    if (employee_data[i]) {
                        var employee = employee_data[i];
                        var emp = `<div class="row"> 
                                        <div class="col-3 d-flex my-auto ">
                                    `
                        if (employee_data[i].img) {
                            console.log(employee_data[i].img);
                            
                            emp += `<img src="data:image/png;base64,${employee_data[i].img}" class="emp-img" alt="${employee_data[i].name} (Image)" />`
                        } else {
                            emp += `<img src="/dps_zkteco_hr_payroll/static/src/image/emp.png" class="emp-img" />`


                            
                        }

                        emp += ` </div> 
                                    <div class="col-9"> 
                                        <div class="row">
                                            <div class="col" style="font-weight:600;">${employee_data[i].name}</div>
                                        </div>
                                        <div class="row">
                                            <div class="col">${employee_data[i].job ? '[' + employee_data[i].job + ']' : "-"}</div>
                                        </div>
                                    </div> 
                                </div>`

                        td.innerHTML = emp;
                        (function (employee) {
                            td.addEventListener("click", function () {
                                self.action.doAction({
                                    name: _t("Employee"),
                                    type: 'ir.actions.act_window',
                                    res_model: 'hr.employee',
                                    domain: [["id", "in", [employee.id]]],
                                    view_mode: 'list,form',
                                    views: [
                                        [false, 'list'],
                                        [false, 'form']
                                    ],
                                    target: 'current'
                                });
                            });
                        })(employee); 
                    } else {
                        td.textContent = "-";
                    }
                    tr.appendChild(td);

                } else if (j === days + 1) {
                    td.style = "text-align:center; background-color:#e2ebb9; font-weight:600; font-size:15px; border-bottom:1px #525252 solid;";
                    td.textContent = employee_data[i].summary['p']
                    tr.appendChild(td);
                    if (employee.all_present) {
                        (function (employee) {
                            td.addEventListener("click", function () {
                                self.action.doAction({
                                    name: _t("Attendance"),
                                    type: 'ir.actions.act_window',
                                    res_model: 'hr.attendance',
                                    domain: [["id", "in", employee.all_present]],
                                    view_mode: 'list,form',
                                    views: [
                                        [false, 'list'],
                                        [false, 'form']
                                    ],
                                    target: 'new'
                                });
                            });
                        })(employee);
                    }
                } else if (j == days + 2) {
                    td.style = "text-align:center; background-color:#ffc9c4; font-weight:600; font-size:15px; border-bottom:1px #525252 solid;";
                    td.textContent = employee_data[i].summary['a']
                    tr.appendChild(td);
                } else if (j == days + 3) {
                    td.style = "text-align:center; background-color:#ffe4b8; font-weight:600; font-size:15px; border-bottom:1px #525252 solid;";
                    td.textContent = employee_data[i].summary['l']
                    tr.appendChild(td);
                    var employee = employee_data[i];
                    if (employee.all_leave) {
                        (function (employee) {
                            td.addEventListener("click", function () {
                                self.action.doAction({
                                    name: _t("Leaves"),
                                    type: 'ir.actions.act_window',
                                    res_model: 'hr.leave',
                                    domain: [["id", "in", employee.all_leave]],
                                    view_mode: 'list,form',
                                    views: [
                                        [false, 'list'],
                                        [false, 'form']
                                    ],
                                    target: 'new'
                                });
                            });
                        })(employee);
                    }
                } else if (j == days + 4) {
                    td.style = "text-align:center; background-color:#e0dfdc; font-weight:600; font-size:15px; border-bottom:1px #525252 solid;";
                    td.textContent = employee_data[i].summary['w']
                    tr.appendChild(td);
                } else if (j == days + 5) {
                    td.style = "text-align:center; background-color:#bfd2ff; font-weight:600; font-size:15px; border-bottom:1px #525252 solid;";
                    td.textContent = employee_data[i].summary['h']
                    tr.appendChild(td);
                    var employee = employee_data[i];
                    if (employee.all_holidays) {
                        (function (employee) {
                            td.addEventListener("click", function () {
                                self.action.doAction({
                                    name: _t("Holidays"),
                                    type: 'ir.actions.act_window',
                                    res_model: 'resource.calendar.leaves',
                                    domain: [["id", "in", employee.all_holidays]],
                                    view_mode: 'list,form',
                                    views: [
                                        [false, 'list'],
                                        [false, 'form']
                                    ],
                                    target: 'new'
                                });
                            });
                        })(employee);
                    }
                }
                else {
                    if (employee_data[i].attendance) {
                        var attendance = employee_data[i].attendance
                        var employee = employee_data[i]
                        if (attendance[j].status === 'absent') {
                            td.style = "text-align:center; font-weight:600; font-size:15px; border-bottom:1px #525252 solid;";
                            td.textContent = "A"
                        } else if (attendance[j].status == 'W') {
                            td.style = "text-align:center; font-weight:600; background-color: #Eeeeee; font-size:15px; border-bottom:1px #525252 solid;";
                            td.textContent = "W"
                        } else if (attendance[j].status === 'l') {
                            td.style = "text-align:center; font-weight:600; color:red; font-size:15px; border-bottom:1px #525252 solid;";
                            td.textContent =  attendance[j].hours;
                            var day_attn = attendance[j];
                            (function (day_attn) {
                                td.addEventListener("click", function () {
                                    self.action.doAction({
                                        name: _t("Leave"),
                                        type: 'ir.actions.act_window',
                                        res_model: 'hr.leave',
                                        domain: [["id", "in", [day_attn.ids]]],
                                        view_mode: 'list,form',
                                        views: [
                                            [false, 'list'],
                                            [false, 'form']
                                        ],
                                        target: 'new'
                                    });
                                });
                            })(day_attn);
                        } else if (attendance[j].status === 'holiday') {
                            td.style = "text-align:center; font-weight:600; color:Blue; font-size:15px; border-bottom:1px #525252 solid;";
                            td.textContent = "H";
                            var day_attn = attendance[j];
                            (function (day_attn) {
                                td.addEventListener("click", function () {
                                    self.action.doAction({
                                        name: _t("Holidays"),
                                        type: 'ir.actions.act_window',
                                        res_model: 'resource.calendar.leaves',
                                        domain: [["id", "in", [day_attn.ids]]],
                                        view_mode: 'list,form',
                                        views: [
                                            [false, 'list'],
                                            [false, 'form']
                                        ],
                                        target: 'new'
                                    });
                                });
                            })(day_attn);
                        } else {
                            td.style = "text-align:center; font-weight:600; color:green; font-size:13px;  border-bottom:1px #525252 solid;";
                            td.textContent = attendance[j].hours + ' H';
                            var day_attn = attendance[j];
                            (function (day_attn) {
                                td.addEventListener("click", function () {
                                    self.action.doAction({
                                        name: _t("Attendance"),
                                        type: 'ir.actions.act_window',
                                        res_model: 'hr.attendance',
                                        domain: [["id", "in", day_attn.ids]],
                                        view_mode: 'list,form',
                                        views: [
                                            [false, 'list'],
                                            [false, 'form']
                                        ],
                                        target: 'new'
                                    });
                                });
                            })(day_attn);
                        }
                    } else {
                        td.textContent = "A";
                    }
                    tr.appendChild(td);
                }
            }
            tbody.appendChild(tr);
        }
    }

    
    async getGreetings() {
        var self = this;
        const now = new Date();
        const hours = now.getHours();
        if (hours >= 5 && hours < 12) {
            self.greetings = "Good Morning";
        }
        else if (hours >= 12 && hours < 18) {
            self.greetings = "Good Afternoon";
        }
        else {
            self.greetings = "Good Evening";
        }
    }

    downloadReport(e) {
        e.stopPropagation();
        e.preventDefault();

        var opt = {
            margin: 1,
            filename: 'AttendanceDashboard.pdf',
            image: { type: 'jpeg', quality: 0.98 },
            html2canvas: { scale: 2 },
            jsPDF: { unit: 'px', format: [1920, 1080], orientation: 'landscape' }
        };
        html2pdf().set(opt).from(document.getElementById("dashboard")).save()

    }

    createCheckIn(e) {
        e.stopPropagation();
        e.preventDefault();
        var self = this;

        self.action.doAction({
            name: _t("Check In"),
            type: 'ir.actions.act_window',
            res_model: 'check_in.check_in',
            domain: [],
            view_mode: 'form',
            views: [[false, 'form']],
            target: 'new'
        });
    }

    createBooking(e) {
        e.stopPropagation();
        e.preventDefault();
        var self = this;

        self.action.doAction({
            name: _t("Booking"),
            type: 'ir.actions.act_window',
            res_model: 'dev.book.hotel',
            domain: [],
            view_mode: 'form',
            views: [[false, 'form']],
            target: 'new'
        });
    }

  

    renderAttendanceDashboardFilter() {
        rpc('/render_attendance_dashboard_filter').then(function (data) {
            var employees = data[0]
            var departments = data[1]

            var employeeSelection = document.getElementById('employee_selection');

            employees.forEach(function (employee) {
                var option = document.createElement('option');
                option.value = employee.id;
                option.textContent = employee.name;
                employeeSelection.appendChild(option);
            });

            var departmentSelection = document.getElementById('department_selection');

            departments.forEach(function (department) {
                var option = document.createElement('option');
                option.value = department.id;
                option.textContent = department.name;
                departmentSelection.appendChild(option);
            });

            

            const date = new Date();
            const monthNames = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

            var monthSelection = document.getElementById("month_selection")
            for (var i = 0; i < monthNames.length; i++) {
                var option = document.createElement('option');
                if (i == date.getMonth()) {
                    option.value = i;
                    option.textContent = monthNames[i];
                    option.selected = true;
                } else {
                    option.value = i;
                    option.textContent = monthNames[i];
                }
                monthSelection.appendChild(option);
            }

            var yearSelection = document.getElementById("year_selection")
            for (var i = 0; i <= 5; i++) {
                var year = date.getFullYear() - i
                var option = document.createElement('option');
                if (year == date.getFullYear()) {
                    option.value = year;
                    option.textContent = year;
                    option.selected = true;
                } else {
                    option.value = year;
                    option.textContent = year;
                }
                yearSelection.appendChild(option);
            }

            
        })
    }

    
    _onchangeAttendanceFilter(ev) {
        const employeeSelect = document.querySelector('#employee_selection');
        const departmentSelect = document.querySelector('#department_selection');
        const monthSelect = document.querySelector('#month_selection');
        const yearSelect = document.querySelector('#year_selection');
    
        let employee_selection = employeeSelect?.value || 'all';
        const department_selection = departmentSelect?.value || 'all';
        const month_selection = monthSelect?.value || 'all';
        const year_selection = yearSelect?.value || 'all';
    
        if (ev.target.id === 'department_selection') {
            rpc('/get_employees_by_department', {
                department_id: department_selection
            }).then((result) => {
                employeeSelect.innerHTML = '';
        
                const allOption = document.createElement('option');
                allOption.value = 'all';
                allOption.textContent = 'All Employees';
                employeeSelect.appendChild(allOption);
        
                result.forEach(emp => {
                    const option = document.createElement('option');
                    option.value = emp.id;
                    option.textContent = emp.name;
                    employeeSelect.appendChild(option);
                });
        
                employee_selection = 'all';
            });
        }
    
        const requestData = {
            employee: employee_selection,
            department: department_selection,
            month: month_selection,
            year: year_selection,
        };
    
        this.getAttendanceData(requestData);
        this.getAttendanceCounterData(requestData);
        this.state.requestData = requestData;
        this.state.currentPage = 1;
        this.getLeaveDetail(this.state.requestData, this.state.rowsPerPage, this.state.currentPage);

        console.log("Updated filters:", this.state.requestData);
    }

    getAttendanceCounterData(requestData) {
        var self = this;
        rpc('/get/attendance/tiles/data', { 'request': requestData }).then(function (result) {
            
            
            self.state.all_employee_data = result['all_employee_data']
            self.state.all_present = result['all_present']
            self.state.all_absent = result['all_absent']
            self.state.on_leave = result['on_leave']
            self.state.late_checkin = result['late_checkin']
            
            
          
        })
    
            
    }

    
    
    getLeaveDetail(requestData, rowsPerPage, currentPage) {
        var self = this;
        rpc('/employee/leave', { 'request': requestData }).then(function (response) {
            var tbody = document.querySelector("#leaveDetail tbody");
            if (!tbody) {
                return;
            }
            tbody.innerHTML = '';

            self.state.leave_summary = Array.isArray(response) ? response : [];

            if (!self.state.leave_summary.length) {
                var tr = document.createElement('tr');
                var td = document.createElement('td');
                td.colSpan = 8;
                td.className = 'text-center text-muted';
                td.textContent = 'No validated leaves found for the selected filters.';
                tr.appendChild(td);
                tbody.appendChild(tr);
                return;
            }

            const start = (currentPage - 1) * rowsPerPage;
            const end = start + rowsPerPage;
            const paginatedData = self.state.leave_summary.slice(start, end);

            paginatedData.forEach((leaveRow) => {
                var tr = document.createElement('tr');
                const newBtn = document.createElement('button');
                newBtn.textContent = 'View';
                newBtn.style = "background-color: #71639e; color: white;";
                newBtn.className = "btn btn-primary";

                const columns = ['employee_id', 'holiday_status_id', 'request_date_from', 'request_date_to', 'duration_display', 'name', 'state'];
                columns.forEach((key) => {
                    let td = document.createElement('td');
                    let value = leaveRow[key];

                    if (key === 'request_date_from' || key === 'request_date_to') {
                        if (value) {
                            let arr = value.split('-');
                            td.textContent = arr[2] + '-' + arr[1] + '-' + arr[0];
                        } else {
                            td.textContent = '-';
                        }
                    } else if (Array.isArray(value) && value.length === 2) {
                        td.textContent = value[1];
                    } else if (value === false || value === null || value === undefined) {
                        td.textContent = '-';
                    } else {
                        td.textContent = value;
                    }
                    tr.appendChild(td);
                });

                newBtn.value = leaveRow.id;
                var btnCell = document.createElement('td');
                btnCell.appendChild(newBtn);
                tr.appendChild(btnCell);
                tbody.appendChild(tr);

                newBtn.addEventListener('click', function () {
                    viewLeave(this.value);
                });
            });
        }).catch(function (error) {
            console.error('Failed to load leave summary:', error);
            var tbody = document.querySelector("#leaveDetail tbody");
            if (tbody) {
                tbody.innerHTML = '<tr><td colspan="8" class="text-center text-danger">Failed to load leave summary. Please check server logs/access rights.</td></tr>';
            }
        });

        function viewLeave(id) {
            self.action.doAction({
                name: _t("Leave"),
                type: 'ir.actions.act_window',
                res_model: 'hr.leave',
                res_id: parseInt(id),
                view_mode: 'form',
                views: [[false, 'form']],
                target: 'new'
            });
        }
    }

    prevPage(e) {
        if (this.state.currentPage > 1) {
            this.state.currentPage--;
            this.getLeaveDetail(this.state.requestData, this.state.rowsPerPage, this.state.currentPage);
            document.getElementById("next_button").disabled = false;
        }
        if (this.state.currentPage == 1) {
            document.getElementById("prev_button").disabled = true;
        } else {
            document.getElementById("prev_button").disabled = false;
        }
    }

    nextPage() {
        if ((this.state.currentPage * this.state.rowsPerPage) < this.state.leave_summary.length) {
            this.state.currentPage++;
            this.getLeaveDetail(this.state.requestData, this.state.rowsPerPage, this.state.currentPage);
            document.getElementById("prev_button").disabled = false;
        }
        if (Math.ceil(this.state.leave_summary.length / this.state.rowsPerPage) == this.state.currentPage) {
            document.getElementById("next_button").disabled = true;
        } else {
            document.getElementById("next_button").disabled = false;
        }
    }


    
}
AttendanceDashboard.template = "AttendanceDashboard"
registry.category("actions").add("attendance_dashboard", AttendanceDashboard)
