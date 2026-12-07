// Mirrors the backend rule in app/models/user.py so users see the same message before submitting.
export const PASSWORD_RULE = "At least 8 characters, with a letter and a number.";
export const isStrongPassword = (p: string) => p.length >= 8 && /[A-Za-z]/.test(p) && /\d/.test(p);
export const isEmail = (e: string) => /^\S+@\S+\.\S+$/.test(e);
