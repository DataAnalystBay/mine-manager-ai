"""
User Management list: a stored email the validator dislikes (a reserved
test domain such as .test) must not turn the whole list into an error,
while new and changed emails are still checked.

Run from backend/:
    python -m unittest test_user_list_schema -v
"""

import unittest
from types import SimpleNamespace

from pydantic import ValidationError

from app.routers.users import CreateUserRequest, ResetPasswordResponse, UpdateUserRequest, UserListItem


class UserListSchemaTests(unittest.TestCase):
    def test_a_stored_test_domain_email_does_not_break_the_list(self):
        row = SimpleNamespace(id=1, company_id=1, full_name="Test Admin", email="admin@site.test",
                              role="Administrator", is_active=True, created_at=None, updated_at=None)
        self.assertEqual(UserListItem.model_validate(row).email, "admin@site.test")
        self.assertEqual(ResetPasswordResponse(message="ok", user_id=1, email="admin@site.test").email, "admin@site.test")

    def test_new_and_changed_emails_are_still_checked(self):
        with self.assertRaises(ValidationError):
            CreateUserRequest(full_name="Test User", email="not-an-email", password="long-enough-1")
        with self.assertRaises(ValidationError):
            UpdateUserRequest(full_name="Test User", email="not-an-email", role="Viewer")
        self.assertEqual(
            CreateUserRequest(full_name="Test User", email="person@example.com", password="long-enough-1").email,
            "person@example.com",
        )


if __name__ == "__main__":
    unittest.main()
