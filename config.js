// ==========================================
// ADMIN LOGIN CREDENTIALS (CHANGE HERE)
// ==========================================
const ADMIN_USERNAME = "nmsadmin";
const ADMIN_PASSWORD = "password";
// ==========================================
// Environment variables with the same names override the values above.
export const USERNAME = process.env.ADMIN_USERNAME || ADMIN_USERNAME;
export const PASSWORD = process.env.ADMIN_PASSWORD || ADMIN_PASSWORD;
export const SESSION_HOURS = 8;
