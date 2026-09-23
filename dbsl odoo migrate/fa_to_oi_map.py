# -*- coding: utf-8 -*-
"""FontAwesome 4 -> Odoo 20 icon mapping.

Odoo 20 removed FontAwesome entirely. Icons are now:
    <i class="oi" data-icon="NAME"/>

Two name spaces are valid:
  * Material Symbols  -- the 606 names in the SHIPPED SUBSET
                         (addons/web/icons.py). Names outside the subset
                         are NOT in the font file and render nothing.
  * oi_* legacy/brand -- the 203 FontAwesome-4 leftovers Odoo kept
                         (web/static/lib/odoo_ui_icons/).

A wrong or absent name is SILENT: no console error, no server log, just an
invisible icon. Every target below is validated against both name sets by
`validate()` before any rewrite runs.

Sizing/behaviour modifiers keep a direct equivalent: fa-2x -> oi-2x etc.
"""

# fa-<key>  ->  data-icon="<value>"
MAP = {
    # --- status / feedback (the high-frequency head of the distribution) ---
    'info-circle': 'info',
    'info': 'info',
    'exclamation-triangle': 'warning',
    'warning': 'warning',
    'exclamation-circle': 'error',
    'check-circle': 'check_circle',
    'check': 'check',
    'check-square-o': 'check_box',
    'times': 'close',
    'times-circle': 'cancel',
    'ban': 'block',
    'question-circle': 'help',
    'minus-circle': 'remove_circle',
    'minus': 'remove',
    'minus-square': 'indeterminate_check_box',
    'minus-square-o': 'indeterminate_check_box',
    'plus-circle': 'add_circle',
    'plus': 'add',
    'plus-square': 'add_box',
    'plus-square-o': 'add_box',
    'circle': 'circle',
    'circle-o-notch': 'progress_activity',
    'spinner': 'progress_activity',
    'bullseye': 'crisis_alert',

    # --- time ---
    'clock-o': 'schedule',
    'clock': 'schedule',
    'history': 'history',
    'hourglass-half': 'hourglass_top',
    'business-time': 'schedule',
    'user-clock': 'schedule',

    # --- calendar ---
    'calendar': 'calendar_today',
    'calendar-o': 'calendar_today',
    'calendar-alt': 'calendar_today',
    'calendar-check': 'event_available',
    'calendar-check-o': 'event_available',
    'calendar-times': 'event_busy',
    'calendar-plus': 'calendar_add_on',
    'calendar-plus-o': 'calendar_add_on',
    'calendar-day': 'calendar_today',
    'calendar-week': 'calendar_today',

    # --- people ---
    'user': 'person',
    'users': 'group',
    'user-circle': 'account_circle',
    'user-circle-o': 'account_circle',
    'user-plus': 'person_add',
    'user-times': 'person_remove',
    'user-check': 'person_add',
    'user-edit': 'edit_square',
    'user-md': 'stethoscope',
    'address-book': 'contact_page',
    'id-card-o': 'badge',
    'id-badge': 'badge',
    'handshake': 'handshake',
    'handshake-o': 'handshake',

    # --- money ---
    'money': 'payments',
    'money-bill-wave': 'payments',
    'usd': 'attach_money',
    'dollar': 'attach_money',
    'dollar-sign': 'attach_money',
    'credit-card': 'credit_card',
    'coins': 'payments',
    'piggy-bank': 'account_balance',
    'wallet': 'payments',
    'bank': 'account_balance',
    'percent': 'percent',
    'receipt': 'receipt_long',
    'file-invoice-dollar': 'receipt_long',
    'calculator': 'calculate',

    # --- files / documents ---
    'file': 'article',
    'file-text': 'description',
    'file-text-o': 'description',
    'file-alt': 'description',
    'file-pdf-o': 'picture_as_pdf',
    'file-excel-o': 'table_chart',
    'file-medical': 'medical_services',
    'files-o': 'content_copy',
    'copy': 'content_copy',
    'clone': 'content_copy',
    'clipboard-list': 'assignment',
    'archive': 'archive',
    'headphones': 'headphones',
    'table': 'table',
    'music': 'music_note',
    'chain-broken': 'link_off',
    'chain': 'link',
    'compass': 'explore',
    'floppy-o': 'save',
    'file-o': 'article',
    'paper-plane-o': 'send',
    'zoom-out': 'zoom_out',
    'zoom-in': 'zoom_in',
    'folder': 'folder',
    'folder-open': 'folder_open',
    'folder-o': 'folder',
    'inbox': 'inbox',
    'book': 'book',
    'bookmark': 'bookmark',
    'print': 'print',
    'paperclip': 'attach_file',

    # --- charts ---
    'line-chart': 'show_chart',
    'chart-line': 'show_chart',
    'bar-chart': 'bar_chart',
    'chart-bar': 'bar_chart',
    'pie-chart': 'pie_chart',
    'chart-pie': 'pie_chart',
    'area-chart': 'area_chart',
    'chart-area': 'area_chart',

    # --- navigation / arrows ---
    'arrow-right': 'arrow_forward',
    'arrow-left': 'arrow_back',
    'arrow-up': 'arrow_upward',
    'arrow-down': 'arrow_downward',
    'long-arrow-right': 'arrow_forward',
    'chevron-right': 'chevron_right',
    'chevron-left': 'chevron_left',
    'chevron-up': 'expand_less',
    'chevron-down': 'expand_more',
    'level-up': 'arrow_upward',
    'external-link': 'open_in_new',
    'link': 'link',
    'share': 'share',
    'share-alt': 'share',
    'reply': 'reply',
    'sign-in': 'login',
    'sign-in-alt': 'login',
    'sign-out': 'logout',
    'sign-out-alt': 'logout',
    'ellipsis-v': 'more_vert',
    'ellipsis-h': 'more_horiz',
    'bars': 'menu',
    'home': 'home',

    # --- actions ---
    'pencil': 'edit',
    'pencil-square-o': 'edit',
    'edit': 'edit',
    'trash': 'delete',
    'trash-o': 'delete',
    'eraser': 'ink_eraser',
    'cut': 'content_cut',
    'scissors': 'content_cut',
    'save': 'save',
    'download': 'download',
    'upload': 'upload',
    'cloud-upload': 'cloud_upload',
    'cloud-download': 'cloud_download',
    'cloud': 'cloud',
    'refresh': 'refresh',
    'sync': 'sync_alt',
    'sync-alt': 'sync_alt',
    'repeat': 'refresh',
    'undo': 'undo',
    'random': 'shuffle',
    'search': 'search',
    'search-plus': 'zoom_in',
    'filter': 'filter_alt',
    'eye': 'visibility',
    'eye-slash': 'visibility_off',
    'lock': 'lock',
    'unlock': 'lock_open',
    'key': 'key',
    'shield': 'security',
    'magic': 'wand_stars',
    'send': 'send',
    'paper-plane': 'send',
    'envelope': 'mail',
    'envelope-o': 'mail',
    'bell': 'notifications',
    'bullhorn': 'campaign',
    'flag': 'flag',
    'tag': 'label',
    'tags': 'label',
    'ticket': 'confirmation_number',
    'gift': 'card_giftcard',
    'star': 'star',
    'certificate': 'badge',
    'trophy': 'badge',
    'graduation-cap': 'school',

    # --- lists / layout ---
    'list': 'format_list_bulleted',
    'list-alt': 'list_alt',
    'list-ul': 'format_list_bulleted',
    'list-ol': 'format_list_numbered',
    'tasks': 'checklist',
    'th': 'grid_view',
    'th-large': 'grid_view',
    'th-list': 'view_list',
    'sitemap': 'account_tree',
    'object-group': 'select_all',
    'sort': 'sort',
    'sort-amount-desc': 'sort',
    'sort-amount-asc': 'sort',
    'exchange': 'swap_horiz',
    'toggle-on': 'toggle_on',
    'toggle-off': 'toggle_off',
    'square-o': 'square',

    # --- devices / infra ---
    'desktop': 'monitor',
    'television': 'tv',
    'mobile': 'smartphone',
    'laptop': 'laptop',
    'database': 'database',
    'server': 'dns',
    'hdd-o': 'storage',
    'microchip': 'memory',
    'plug': 'power',
    'power-off': 'power_settings_new',
    'bolt': 'flash_on',
    'wifi': 'wifi',
    'rss': 'rss_feed',
    'code': 'code',
    'terminal': 'terminal',
    'bug': 'bug_report',
    'cog': 'settings',
    'cogs': 'settings',
    'wrench': 'build',
    'barcode': 'barcode',
    'qrcode': 'qr_code',
    'camera': 'photo_camera',
    'video-camera': 'videocam',
    'image': 'image',
    'volume-up': 'volume_up',
    'phone': 'phone',
    'fingerprint': 'pan_tool_alt',
    'hashtag': 'tag',
    'puzzle-piece': 'extension',
    'life-ring': 'support',
    'globe': 'public',
    'map': 'map',
    'map-o': 'map',
    'map-marker': 'location_on',
    'sitemap-o': 'account_tree',

    # --- business / logistics ---
    'building': 'business',
    'building-o': 'business',
    'industry': 'factory',
    'store': 'storefront',
    'shopping-cart': 'shopping_cart',
    'truck': 'local_shipping',
    'shipping-fast': 'local_shipping',
    'package': 'package_2',
    'cubes': 'inventory_2',
    'briefcase': 'work',
    'car': 'directions_car',
    'plane': 'flight',
    'rocket': 'rocket_launch',
    'hard-hat': 'work',
    'flask': 'science',
    'stethoscope': 'stethoscope',
    'hospital': 'local_hospital',
    'hospital-o': 'local_hospital',
    'heartbeat': 'cardiology',
    'pills': 'medical_services',
    'spa': 'medical_services',
    'umbrella-beach': 'umbrella',
    'fire': 'whatshot',
    'birthday-cake': 'cake',

    # --- media controls ---
    'play': 'play_arrow',
    'play-circle': 'play_circle',
    'pause': 'pause',
    'stop': 'stop',

    # --- comments / social ---
    'comment-o': 'chat_bubble',
    'commenting-o': 'chat_bubble',
    'comments': 'forum',

    # --- weather / misc ---
    'sun-o': 'light_mode',
    'moon-o': 'dark_mode',
    'lightbulb-o': 'lightbulb',
    'hand-pointer': 'pan_tool_alt',
    'hand-pointer-o': 'pan_tool_alt',
    'hand-paper-o': 'pan_tool_alt',
    'smile-o': 'sentiment_satisfied',
    'meh-o': 'sentiment_neutral',
    'frown-o': 'sentiment_dissatisfied',

    # --- brands: keep the oi_ legacy font ---
    'facebook': 'oi_facebook',
    'instagram': 'oi_instagram',
    'whatsapp': 'oi_whatsapp',
    'twitter': 'oi_x',
    'linkedin': 'oi_linkedin',
    'youtube': 'oi_youtube',
    'github': 'oi_github',
}

# fa-<key> is a modifier, not an icon: rewrite the CLASS, not data-icon.
MODIFIERS = {
    '2x': 'oi-2x', '3x': 'oi-3x', '4x': 'oi-4x', '5x': 'oi-5x',
    'lg': 'oi-lg', 'sm': 'oi-sm', 
    'fw': 'oi-fw', 'spin': 'oi-spin', 'pulse': 'oi-pulse',
    'rotate-90': 'oi-rotate-90', 'rotate-180': 'oi-rotate-180',
    'rotate-270': 'oi-rotate-270',
    'flip-horizontal': 'oi-flip-horizontal', 'flip-vertical': 'oi-flip-vertical',
}


def validate(material_names, oi_names):
    """Return (ok, problems). Every target must exist in the shipped fonts."""
    problems = []
    for fa, target in sorted(MAP.items()):
        if target.startswith('oi_'):
            if target not in oi_names:
                problems.append((fa, target, 'not in odoo_ui_icons font'))
        elif target not in material_names:
            problems.append((fa, target, 'NOT IN MATERIAL SYMBOLS SUBSET'))
    return (not problems), problems
