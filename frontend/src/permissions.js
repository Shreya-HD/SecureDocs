// Permission helpers for permission-aware navigation/actions.
// The backend enforces every permission server-side; these helpers
// only decide what the UI shows. Profile comes from GET /profile,
// which now includes effective RBAC permission keys.

export function userPermissions(user) {
  return Array.isArray(user?.permissions) ? user.permissions : [];
}

export function hasPermission(user, permission) {
  return userPermissions(user).includes(permission);
}

export function hasAnyPermission(user, permissions) {
  const owned = userPermissions(user);
  return permissions.some((permission) => owned.includes(permission));
}

export function hasRole(user, slug) {
  const roles = Array.isArray(user?.roles) ? user.roles : [];
  return roles.includes(slug);
}
