export interface AuthenticatedUser {
  id: string;
  username: string;
}

export interface AuthSession extends AuthenticatedUser {
  csrfToken: string;
}

export interface LoginResult {
  user: AuthenticatedUser;
  csrfToken: string;
  expiresIn: number;
}
