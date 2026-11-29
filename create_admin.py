"""Admin bootstrap is performed through the one-time /admin/setup page.

Set ADMIN_SETUP_TOKEN in the environment, visit /admin/setup once, then remove
ADMIN_SETUP_TOKEN from the hosting environment after the first administrator
has been created. This script intentionally does not create administrator
accounts to avoid bypassing the one-time setup flow.
"""

if __name__ == "__main__":
    print("Use the one-time /admin/setup page with ADMIN_SETUP_TOKEN.")
