// Single source of truth for roles, dropdown options and which sections each role can see.
export const SECTIONS = {
    Overview: "Crawl progress and classification summary.",
    "Knowledge Graph": "Domains, identifiers and how they connect.",
    Organizations: "Detected clusters with confidence scores.",
    Search: "Look up a domain, identifier or crime category.",
    Alerts: "High-confidence organizations flagged for review.",
    Reports: "Export findings as CSV, JSON or PDF.",
  };
  
  export const ROLE_LABEL = {
    admin: "Admin",
    investigator: "Investigator",
    analyst: "Analyst",
    researcher: "Researcher",
  };
  
  // Roles a person can pick when registering. Admin is never self-selectable.
  export const SELF_ROLES = [
    ["investigator", "Investigator", "Reviews alerts and organizations, and exports reports."],
    ["analyst", "Analyst", "Explores the knowledge graph and detected organizations."],
    ["researcher", "Researcher", "Read-only access to the overview, graph and search."],
  ];
  
  export const ORG_TYPES = [
    ["law_enforcement", "Law enforcement agency"],
    ["cybersecurity", "Cybersecurity company"],
    ["academic", "University or research institute"],
    ["other", "Other"],
  ];
  export const ORG_LABEL = Object.fromEntries(ORG_TYPES);
  
  export const ROLE_SECTIONS = {
    admin: Object.keys(SECTIONS),
    investigator: ["Overview", "Knowledge Graph", "Organizations", "Search", "Alerts", "Reports"],
    analyst: ["Overview", "Knowledge Graph", "Organizations", "Search", "Reports"],
    researcher: ["Overview", "Knowledge Graph", "Search"],
  };