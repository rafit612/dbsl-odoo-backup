# -*- coding: utf-8 -*-

def pre_init_hook(env):
    """
    Pre-init hook to add columns to res_users table before model loading
    """
    cr = env.cr
    # Check if enable_idle column exists
    cr.execute("""
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name='res_users' AND column_name='enable_idle'
    """)
    if not cr.fetchone():
        # Add enable_idle column
        cr.execute("""
            ALTER TABLE res_users 
            ADD COLUMN enable_idle BOOLEAN DEFAULT FALSE
        """)
    
    # Check if idle_time column exists
    cr.execute("""
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name='res_users' AND column_name='idle_time'
    """)
    if not cr.fetchone():
        # Add idle_time column
        cr.execute("""
            ALTER TABLE res_users 
            ADD COLUMN idle_time INTEGER DEFAULT 10
        """)
        
    # Add constraint if it doesn't exist
    cr.execute("""
        SELECT constraint_name
        FROM information_schema.table_constraints
        WHERE table_name='res_users' AND constraint_name='res_users_positive_idle_time'
    """)
    if not cr.fetchone():
        cr.execute("""
            ALTER TABLE res_users
            ADD CONSTRAINT res_users_positive_idle_time
            CHECK (idle_time >= 1)
        """)

    # Menu hiding columns
    menu_hiding_columns = [
        'hide_doctor_menu',
        'hide_offering_menu',
        'hide_appointment_menu',
        'hide_mutho_sms_marketing_menu',
        'hide_kiosk_mode_menu'
    ]

    for column_name in menu_hiding_columns:
        cr.execute("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name='res_users' AND column_name=%s
        """, (column_name,))
        if not cr.fetchone():
            cr.execute(f"""
                ALTER TABLE res_users
                ADD COLUMN {column_name} BOOLEAN DEFAULT FALSE
            """)

    # Add has_contact column to hospital_patient table if it exists (only during upgrade)
    cr.execute("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_name='hospital_patient'
    """)
    if cr.fetchone():
        # Table exists, check if column needs to be added
        cr.execute("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name='hospital_patient' AND column_name='has_contact'
        """)
        if not cr.fetchone():
            # Add has_contact column
            cr.execute("""
                ALTER TABLE hospital_patient
                ADD COLUMN has_contact BOOLEAN DEFAULT FALSE
            """)

            # Update existing records - set has_contact to true if partner_id exists
            cr.execute("""
                UPDATE hospital_patient
                SET has_contact = CASE
                    WHEN partner_id IS NOT NULL THEN TRUE
                    ELSE FALSE
                END
            """)