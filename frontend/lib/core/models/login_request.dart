class LoginRequest {
  final String email;
  final String password;

  const LoginRequest({
    required this.email,
    required this.password,
  });

  Map<String, dynamic> toJson() {
    if (email.isEmpty) {
      throw FormatException('Email cannot be empty');
    }
    if (password.isEmpty) {
      throw FormatException('Password cannot be empty');
    }
    return {
      'email': email,
      'password': password,
    };
  }
}