from jose import jwt

SECRET_KEY = "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8s9t0u1v2w3x4y5z6"
ALGORITHM = "HS256"

def generate_test_token():
    payload = {"sub": "user1", "exp": 9999999999}
    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    print(f"Generated token: {token}")
    return token

if __name__ == "__main__":
    generate_test_token()