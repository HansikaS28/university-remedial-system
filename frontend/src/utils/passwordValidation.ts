export function validatePasswordStrength(password: string, confirmPassword?: string): string | null {
  if (!password || password.length < 8 || password !== password.trim()) {
    return 'Password must be at least 8 characters long without leading or trailing spaces.';
  }
  if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) {
    return 'Password must include at least one letter and one number.';
  }
  if (confirmPassword !== undefined && password !== confirmPassword) {
    return 'Password and confirmation do not match.';
  }
  return null;
}
