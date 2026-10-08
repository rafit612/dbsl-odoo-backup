from odoo import http
from odoo.http import request

class MessageController(http.Controller):
    @http.route('/test/message/submit', type='http', auth="public", website=True)
    def submit_message(self, **post):
        if post.get('name') and post.get('message'):
            # Create message record
            message = request.env['my.test.message'].create({
                'name': post.get('name'),
                'message': post.get('message')
            })
            
            # Return JavaScript to open Discuss chat
            return f"""
                <script>
                    window.open('/web#action=mail.action_discuss&active_id={message.id}');
                </script>
                <div class="alert alert-success">Message submitted successfully!</div>
            """
        return request.render('my_test_module_two.message_error')
