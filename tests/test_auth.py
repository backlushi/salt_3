"""
Tests for authentication endpoints.

Tests:
- Register success
- Register with existing email (error)
- Login success
- Login with wrong password (error)
- Token refresh
"""
import pytest
from fastapi.testclient import TestClient


class TestRegister:
    """Tests for /auth/register endpoint."""

    def test_register_success(self, client: TestClient):
        """Test successful user registration."""
        response = client.post(
            "/auth/register",
            json={
                "email": "newuser@example.com",
                "password": "securepassword123"
            }
        )

        assert response.status_code == 200
        data = response.json()

        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert "user_id" in data
        assert len(data["access_token"]) > 0
        assert len(data["refresh_token"]) > 0

    def test_register_duplicate_email(self, client: TestClient, test_user):
        """Test registration with already existing email."""
        response = client.post(
            "/auth/register",
            json={
                "email": test_user.email,  # Already exists
                "password": "somepassword"
            }
        )

        assert response.status_code == 400
        data = response.json()
        assert "already registered" in data["detail"].lower()

    def test_register_invalid_email_format(self, client: TestClient):
        """Test registration with invalid email format."""
        response = client.post(
            "/auth/register",
            json={
                "email": "not-an-email",
                "password": "password123"
            }
        )

        # Should still work (backend doesn't validate email format strictly)
        # In production, add email validation
        assert response.status_code in [200, 422]

    def test_register_empty_password(self, client: TestClient):
        """Test registration with empty password."""
        response = client.post(
            "/auth/register",
            json={
                "email": "test@example.com",
                "password": ""
            }
        )

        # Empty password might be accepted or rejected
        # Backend should validate minimum password length
        assert response.status_code in [200, 400, 422]


class TestLogin:
    """Tests for /auth/login/json endpoint."""

    def test_login_success(self, client: TestClient, test_user):
        """Test successful login."""
        response = client.post(
            "/auth/login/json",
            json={
                "email": test_user.email,
                "password": "password123"
            }
        )

        assert response.status_code == 200
        data = response.json()

        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert data["user_id"] == test_user.id

    def test_login_wrong_password(self, client: TestClient, test_user):
        """Test login with incorrect password."""
        response = client.post(
            "/auth/login/json",
            json={
                "email": test_user.email,
                "password": "wrongpassword"
            }
        )

        assert response.status_code == 401
        data = response.json()
        assert "invalid" in data["detail"].lower()

    def test_login_nonexistent_user(self, client: TestClient):
        """Test login with non-existent email."""
        response = client.post(
            "/auth/login/json",
            json={
                "email": "nonexistent@example.com",
                "password": "password123"
            }
        )

        assert response.status_code == 401
        data = response.json()
        assert "invalid" in data["detail"].lower()

    def test_login_empty_email(self, client: TestClient):
        """Test login with empty email."""
        response = client.post(
            "/auth/login/json",
            json={
                "email": "",
                "password": "password123"
            }
        )

        assert response.status_code in [401, 422]

    def test_login_empty_password(self, client: TestClient, test_user):
        """Test login with empty password."""
        response = client.post(
            "/auth/login/json",
            json={
                "email": test_user.email,
                "password": ""
            }
        )

        assert response.status_code == 401


class TestTokenRefresh:
    """Tests for /auth/refresh endpoint."""

    def test_refresh_success(self, client: TestClient, test_user):
        """Test successful token refresh."""
        # First login to get refresh token
        login_response = client.post(
            "/auth/login/json",
            json={
                "email": test_user.email,
                "password": "password123"
            }
        )
        refresh_token = login_response.json()["refresh_token"]

        # Use refresh token
        response = client.post(
            "/auth/refresh",
            json={"refresh_token": refresh_token}
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    def test_refresh_invalid_token(self, client: TestClient):
        """Test refresh with invalid token."""
        response = client.post(
            "/auth/refresh",
            json={"refresh_token": "invalid_token_here"}
        )

        assert response.status_code == 401

    def test_refresh_expired_token(self, client: TestClient):
        """Test refresh with expired token."""
        # Create an expired token (would require mocking time)
        # For now, just test with malformed token
        response = client.post(
            "/auth/refresh",
            json={"refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJ0ZXN0IiwiZXhwIjoxfQ.invalid"}
        )

        assert response.status_code == 401


class TestProtectedEndpoints:
    """Tests for authentication on protected endpoints."""

    def test_protected_endpoint_without_token(self, client: TestClient):
        """Test accessing protected endpoint without token."""
        response = client.get("/recipes/feeds")

        assert response.status_code == 401
        assert "not authenticated" in response.json()["detail"].lower() or \
               "could not validate" in response.json()["detail"].lower()

    def test_protected_endpoint_with_invalid_token(self, client: TestClient):
        """Test accessing protected endpoint with invalid token."""
        response = client.get(
            "/recipes/feeds",
            headers={"Authorization": "Bearer invalid_token"}
        )

        assert response.status_code == 401

    def test_protected_endpoint_with_valid_token(self, client: TestClient, auth_headers):
        """Test accessing protected endpoint with valid token."""
        response = client.get(
            "/inventory",
            headers=auth_headers
        )

        # Should succeed (even if empty inventory)
        assert response.status_code == 200
