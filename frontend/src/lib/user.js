export const displayName = (user) => (user?.name || "").trim() || (user?.email || "").split("@")[0] || "";

export const isBusiness = (user) => !!user && (user.role === "enterprise" || user.describes === "business" || user.signup_path === "business");

export const accountTypeLabel = (user) => {
  if (!user) return "";
  if (isBusiness(user)) return "Business";
  if (user.role === "artist") return (user.artist_roles || []).includes("label") ? "Label" : "Artist";
  return user.role ? user.role.charAt(0).toUpperCase() + user.role.slice(1) : "";
};
