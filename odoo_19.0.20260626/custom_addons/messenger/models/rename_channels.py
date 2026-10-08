#!/usr/bin/env python
# -*- coding: utf-8 -*-

# Script to rename all Facebook Messenger channels to "FB [sender_id]" format

import logging

_logger = logging.getLogger(__name__)


def rename_all_messenger_threads(env):
    """Rename all messenger threads to FB [sender_id] format"""
    print("Starting to rename all messenger threads...")

    # Find all messenger senders with discuss channels
    senders = env['messenger.sender'].sudo().search([
        ('discuss_channel_id', '!=', False)
    ])

    print(f"Found {len(senders)} messenger senders with discuss channels")
    renamed_count = 0
    error_count = 0

    # Rename each channel
    for sender in senders:
        try:
            channel = sender.discuss_channel_id
            old_name = channel.name
            new_name = f"FB {sender.sender}"

            # Update the channel name
            channel.sudo().write({
                'name': new_name
            })

            renamed_count += 1
            print(f"Renamed: '{old_name}' -> '{new_name}'")

        except Exception as e:
            error_count += 1
            print(f"Error renaming channel for sender {sender.id}: {e}")

    # Send notifications to update channel names in UI
    try:
        for sender in senders:
            if sender.discuss_channel_id:
                channel = sender.discuss_channel_id
                env['bus.bus']._sendone(
                    f"{env.cr.dbname},discuss.channel,{channel.id}",
                    'discuss.channel/renamed',
                    {
                        'id': channel.id,
                        'name': f"FB {sender.sender}"
                    }
                )
    except Exception as e:
        print(f"Error sending bus notifications: {e}")

    # Commit the changes
    env.cr.commit()

    print(f"Results: Renamed {renamed_count} channels successfully, {error_count} errors")
    print("Done!")


# Execute the function when script is run
if __name__ == "__main__":
    # This part is executed when run via Odoo shell
    rename_all_messenger_threads(env)