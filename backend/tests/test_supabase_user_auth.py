"""Tests that Supabase database clients receive the verified user's JWT."""

import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend.core.security import AuthenticatedUser
from backend.db.client import get_user_supabase_client


class TestSupabaseUserClient(unittest.TestCase):
    @patch("backend.db.client._new_client")
    def test_user_scoped_client_forwards_verified_access_token(self, new_client):
        user = AuthenticatedUser(
            user_id="user-1",
            email="student@example.com",
            access_token="test-access-token",
        )
        expected_client = object()
        new_client.return_value = expected_client

        result = get_user_supabase_client(user)

        self.assertIs(result, expected_client)
        new_client.assert_called_once_with("test-access-token")

    def test_user_scoped_client_rejects_missing_access_token(self):
        user = AuthenticatedUser(user_id="user-1", email="student@example.com", access_token="")
        with self.assertRaises(HTTPException) as ctx:
            get_user_supabase_client(user)
        self.assertEqual(ctx.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
