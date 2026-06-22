"""
services/claude_service.py
Offline DQL knowledge base — no API key required.
Covers all common Documentum scenarios using keyword pattern matching.
"""

import re
import logging

logger = logging.getLogger(__name__)


# ============================================================
# KNOWLEDGE BASE
# Each entry: pattern list, dql, explanation, risk, suggestion
# ============================================================
KNOWLEDGE_BASE = [

    # ---- dm_user queries ----
    {
        "patterns": ["active user", "all active user", "show active user", "list active user"],
        "dql": "SELECT user_name, user_login_name, user_address\nFROM dm_user\nWHERE user_state = 0",
        "explanation": "Retrieves all active users from the repository. user_state = 0 means the user is active.",
        "risk": "Low",
        "risk_reason": "Targets dm_user with a specific filter. Returns a bounded result set.",
        "suggestion": "Add AND user_is_internal_user = TRUE to limit results to internal repository users only."
    },
    {
        "patterns": ["inactive user", "all inactive user", "show inactive user", "list inactive user", "disabled user"],
        "dql": "SELECT user_name, user_login_name, user_address\nFROM dm_user\nWHERE user_state = 1",
        "explanation": "Retrieves all inactive (disabled) users from the repository. user_state = 1 means the user is inactive.",
        "risk": "Low",
        "risk_reason": "Targets dm_user with a specific filter. Returns a bounded result set.",
        "suggestion": "Cross-check with dm_group to identify which groups these inactive users still belong to."
    },
    {
        "patterns": ["all user", "list all user", "show all user", "list user", "show user"],
        "dql": "SELECT user_name, user_login_name, user_state, user_address\nFROM dm_user\nORDER BY user_name",
        "explanation": "Retrieves all users from the repository along with their login name, state, and address.",
        "risk": "Medium",
        "risk_reason": "No filter applied — will return all users in the repository.",
        "suggestion": "Add WHERE user_state = 0 to filter active users only, reducing result size."
    },
    {
        "patterns": ["internal user", "list internal user", "show internal user"],
        "dql": "SELECT user_name, user_login_name, user_address\nFROM dm_user\nWHERE user_is_internal_user = TRUE\nAND user_state = 0",
        "explanation": "Retrieves all active internal users of the repository.",
        "risk": "Low",
        "risk_reason": "Filtered by both user type and state — returns a bounded result.",
        "suggestion": "Add ORDER BY user_name for easier reading."
    },

    # ---- dm_group queries ----
    {
        "patterns": ["all group", "list group", "show group", "list all group"],
        "dql": "SELECT group_name, owner_name\nFROM dm_group\nORDER BY group_name",
        "explanation": "Lists all groups defined in the repository along with their owners.",
        "risk": "Low",
        "risk_reason": "dm_group is a small table — safe to query without filters.",
        "suggestion": "Add WHERE group_class = 0 to filter regular groups only, excluding system groups."
    },
    {
        "patterns": ["user in", "users in", "member of", "belong to", "users belonging"],
        "dql": "SELECT users_names\nFROM dm_group\nWHERE group_name = 'Finance'",
        "explanation": "Retrieves all members of the Finance group. Replace 'Finance' with your actual group name. users_names is a repeating attribute that holds all direct members.",
        "risk": "Low",
        "risk_reason": "Targets a specific group by name — very fast lookup.",
        "suggestion": "Also check groups_names attribute to see nested groups within this group."
    },
    {
        "patterns": ["finance group", "group finance"],
        "dql": "SELECT users_names\nFROM dm_group\nWHERE group_name = 'Finance'",
        "explanation": "Retrieves all members of the Finance group. users_names is a repeating attribute listing all direct members.",
        "risk": "Low",
        "risk_reason": "Single group lookup by name — minimal performance impact.",
        "suggestion": "Also check groups_names to identify any nested sub-groups inside Finance."
    },

    # ---- dm_document queries ----
    {
        "patterns": ["document last 30 day", "document 30 day", "last 30 day", "past 30 day", "created last 30", "created in last 30"],
        "dql": "SELECT object_name, owner_name, r_creation_date\nFROM dm_document\nWHERE r_creation_date > DATE(TODAY)-30\nORDER BY r_creation_date DESC",
        "explanation": "Retrieves all documents created in the last 30 days. DATE(TODAY)-30 dynamically calculates the date 30 days ago.",
        "risk": "Medium",
        "risk_reason": "Scans dm_document over a 30-day window — could return a large result set.",
        "suggestion": "Add IN CABINET '/YourCabinet' to restrict results to a specific cabinet."
    },
    {
        "patterns": ["document last 7 day", "document 7 day", "last 7 day", "past 7 day", "last week"],
        "dql": "SELECT object_name, owner_name, r_creation_date\nFROM dm_document\nWHERE r_creation_date > DATE(TODAY)-7\nORDER BY r_creation_date DESC",
        "explanation": "Retrieves all documents created in the last 7 days.",
        "risk": "Low",
        "risk_reason": "7-day window limits the result set to a manageable size.",
        "suggestion": "Add AND owner_name = 'username' to filter by a specific user."
    },
    {
        "patterns": ["document last 90 day", "document 90 day", "last 90 day", "past 90 day", "90 days"],
        "dql": "SELECT object_name, owner_name, r_modify_date\nFROM dm_document\nWHERE r_modify_date > DATE(TODAY)-90\nORDER BY r_modify_date DESC",
        "explanation": "Retrieves all documents modified in the last 90 days using r_modify_date.",
        "risk": "Medium",
        "risk_reason": "90-day range on dm_document may return a very large number of records.",
        "suggestion": "Narrow the scope by adding IN CABINET '/CabinetName' or filtering by owner_name."
    },
    {
        "patterns": ["document yesterday", "created yesterday", "modified yesterday"],
        "dql": "SELECT object_name, owner_name, r_creation_date\nFROM dm_document\nWHERE r_creation_date > DATE(TODAY)-1\nAND r_creation_date < DATE(TODAY)\nORDER BY r_creation_date DESC",
        "explanation": "Retrieves documents created yesterday — between midnight two days ago and midnight today.",
        "risk": "Low",
        "risk_reason": "Single-day window keeps the result set small.",
        "suggestion": "Useful for validating overnight migration or batch ingestion jobs."
    },
    {
        "patterns": ["document today", "created today"],
        "dql": "SELECT object_name, owner_name, r_creation_date\nFROM dm_document\nWHERE r_creation_date >= DATE(TODAY)\nORDER BY r_creation_date DESC",
        "explanation": "Retrieves all documents created today from midnight onwards.",
        "risk": "Low",
        "risk_reason": "Single-day window — result set is naturally bounded.",
        "suggestion": "Add ORDER BY r_creation_date DESC to see the most recent documents first."
    },
    {
        "patterns": ["document owned by", "documents owned by", "owned by", "document by"],
        "dql": "SELECT object_name, r_creation_date, r_modify_date\nFROM dm_document\nWHERE owner_name = 'kumar'\nORDER BY r_modify_date DESC",
        "explanation": "Retrieves all documents owned by 'kumar'. Replace 'kumar' with the actual username. owner_name stores the login name of the document owner.",
        "risk": "Low",
        "risk_reason": "Filtered by a specific owner — returns a bounded result set.",
        "suggestion": "Add AND r_modify_date > DATE(TODAY)-90 to limit to recently modified documents."
    },
    {
        "patterns": ["all document", "list document", "show document", "list all document"],
        "dql": "SELECT object_name, owner_name, r_creation_date, r_modify_date\nFROM dm_document\nORDER BY r_modify_date DESC",
        "explanation": "Retrieves all documents in the repository. This may return a very large number of records.",
        "risk": "High",
        "risk_reason": "No filter on dm_document — could scan millions of records and impact performance.",
        "suggestion": "Always add a date filter or cabinet filter. Example: WHERE r_modify_date > DATE(TODAY)-30"
    },
    {
        "patterns": ["document modified", "modified document", "recently modified"],
        "dql": "SELECT object_name, owner_name, r_modify_date\nFROM dm_document\nWHERE r_modify_date > DATE(TODAY)-30\nORDER BY r_modify_date DESC",
        "explanation": "Retrieves documents modified in the last 30 days, ordered by most recently modified first.",
        "risk": "Medium",
        "risk_reason": "30-day scan on dm_document — result size depends on repository activity.",
        "suggestion": "Add IN CABINET '/CabinetName' to restrict to a specific area of the repository."
    },

    # ---- dm_folder / dm_cabinet ----
    {
        "patterns": ["all cabinet", "list cabinet", "show cabinet", "list all cabinet"],
        "dql": "SELECT object_name, owner_name, r_creation_date\nFROM dm_cabinet\nORDER BY object_name",
        "explanation": "Lists all cabinets in the repository. Cabinets are the top-level containers in Documentum.",
        "risk": "Low",
        "risk_reason": "dm_cabinet is a small table — typically fewer than 100 records.",
        "suggestion": "Add WHERE owner_name = 'username' to see cabinets owned by a specific user."
    },
    {
        "patterns": ["all folder", "list folder", "show folder", "list all folder"],
        "dql": "SELECT object_name, owner_name, r_folder_path\nFROM dm_folder\nORDER BY object_name",
        "explanation": "Lists all folders in the repository along with their full paths.",
        "risk": "High",
        "risk_reason": "dm_folder can contain millions of records in large repositories.",
        "suggestion": "Filter by cabinet: ADD IN CABINET '/CabinetName' to limit scope."
    },

    # ---- dm_acl ----
    {
        "patterns": ["all acl", "list acl", "show acl", "acl object", "access control"],
        "dql": "SELECT object_name, owner_name, acl_class\nFROM dm_acl\nORDER BY object_name",
        "explanation": "Lists all Access Control List objects. acl_class values: 0=regular, 1=system, 2=folder ACL.",
        "risk": "Low",
        "risk_reason": "dm_acl is typically a small table — safe to query without filters.",
        "suggestion": "Add WHERE acl_class = 0 to show only regular (non-system) ACLs."
    },

    # ---- dm_workflow ----
    {
        "patterns": ["running workflow", "active workflow", "current workflow", "workflow running"],
        "dql": "SELECT object_name, supervisor_name, r_creation_date\nFROM dm_workflow\nWHERE runtime_state = 0\nORDER BY r_creation_date DESC",
        "explanation": "Retrieves all currently running workflows. runtime_state = 0 means the workflow is active and running.",
        "risk": "Low",
        "risk_reason": "Filtered by runtime_state — returns only active workflows.",
        "suggestion": "Add AND supervisor_name = 'username' to find workflows started by a specific user."
    },
    {
        "patterns": ["suspended workflow", "paused workflow", "workflow suspended"],
        "dql": "SELECT object_name, supervisor_name, r_creation_date\nFROM dm_workflow\nWHERE runtime_state = 1",
        "explanation": "Retrieves all suspended (paused) workflows. runtime_state = 1 means the workflow is suspended.",
        "risk": "Low",
        "risk_reason": "Filtered query on dm_workflow — returns a bounded set.",
        "suggestion": "Compare with runtime_state = 2 (halted) to get a full picture of non-running workflows."
    },
    {
        "patterns": ["all workflow", "list workflow", "show workflow"],
        "dql": "SELECT object_name, supervisor_name, runtime_state, r_creation_date\nFROM dm_workflow\nORDER BY r_creation_date DESC",
        "explanation": "Lists all workflows. runtime_state: 0=running, 1=suspended, 2=halted, 3=finished.",
        "risk": "Low",
        "risk_reason": "dm_workflow is typically a manageable-sized table.",
        "suggestion": "Filter by runtime_state to focus on a specific workflow status."
    },

    # ---- dm_job ----
    {
        "patterns": ["all job", "list job", "show job", "scheduled job", "active job"],
        "dql": "SELECT object_name, is_inactive, start_date, next_invocation\nFROM dm_job\nORDER BY object_name",
        "explanation": "Lists all scheduled jobs in the repository, including their active/inactive status and next scheduled run.",
        "risk": "Low",
        "risk_reason": "dm_job is a small system table — safe to query without filters.",
        "suggestion": "Add WHERE is_inactive = FALSE to show only currently active (enabled) jobs."
    },

    # ---- dm_process ----
    {
        "patterns": ["all process", "list process", "workflow process", "process definition"],
        "dql": "SELECT object_name, owner_name, r_creation_date\nFROM dm_process\nORDER BY object_name",
        "explanation": "Lists all workflow process definitions in the repository.",
        "risk": "Low",
        "risk_reason": "dm_process holds process templates, typically a small table.",
        "suggestion": "Add WHERE owner_name = 'username' to find processes created by a specific user."
    },

    # ---- Migration / audit ----
    {
        "patterns": ["migrated document", "migration", "migrated yesterday", "migrated today"],
        "dql": "SELECT object_name, owner_name, r_creation_date\nFROM dm_document\nWHERE r_creation_date > DATE(TODAY)-1\nAND r_creation_date < DATE(TODAY)\nORDER BY r_creation_date DESC",
        "explanation": "Retrieves documents created (imported) yesterday — useful for validating overnight migration batches.",
        "risk": "Low",
        "risk_reason": "Single-day window keeps results bounded.",
        "suggestion": "Add IN CABINET '/MigrationCabinet' to focus on the migration target area."
    },

    # ---- Audit ----
    {
        "patterns": ["audit", "document audit", "audit report"],
        "dql": "SELECT object_name, owner_name, r_creation_date, r_modify_date\nFROM dm_document\nWHERE r_modify_date > DATE(TODAY)-90\nORDER BY r_modify_date DESC",
        "explanation": "Generates an audit-friendly list of documents modified in the last 90 days, including owner and timestamps.",
        "risk": "Medium",
        "risk_reason": "90-day scan on dm_document — may return large results in active repositories.",
        "suggestion": "Add a cabinet or type filter to narrow scope for specific audit requirements."
    },

    # ---- Checked-out / locked documents ----
    {
        "patterns": ["checked out document", "checked out", "locked document", "locked file", "currently locked"],
        "dql": "SELECT object_name, owner_name, r_lock_owner, r_lock_date\nFROM dm_document\nWHERE r_lock_owner IS NOT NULLSTRING\nORDER BY r_lock_date DESC",
        "explanation": "Retrieves all documents currently checked out (locked). r_lock_owner holds the user who has the lock; NULLSTRING is the Documentum idiom for an empty repeating/single attribute.",
        "risk": "Low",
        "risk_reason": "Filtered by lock state — only returns the typically small set of checked-out objects.",
        "suggestion": "Add AND r_lock_owner = 'username' to see documents locked by a specific user."
    },

    # ---- Documents by format / content type ----
    {
        "patterns": ["pdf document", "pdf file", "document format pdf", "all pdf"],
        "dql": "SELECT object_name, owner_name, r_content_size, r_modify_date\nFROM dm_document\nWHERE a_content_type = 'pdf'\nORDER BY r_modify_date DESC",
        "explanation": "Retrieves all documents whose primary content format is PDF. a_content_type stores the format name (e.g. pdf, msw12, excel12book).",
        "risk": "Medium",
        "risk_reason": "Filters by format but not by date or location — could still be large in a big repository.",
        "suggestion": "Add AND r_modify_date > DATE(TODAY)-30 to limit to recently changed PDFs."
    },
    {
        "patterns": ["document by format", "documents by format", "group by format", "format breakdown", "count by format"],
        "dql": "SELECT a_content_type, COUNT(*) AS doc_count\nFROM dm_document\nGROUP BY a_content_type\nORDER BY doc_count DESC",
        "explanation": "Returns a count of documents grouped by their content format — a quick storage/composition breakdown of the repository.",
        "risk": "Medium",
        "risk_reason": "Aggregates across all of dm_document; the GROUP BY scans every row but returns only a small summary.",
        "suggestion": "Add a WHERE clause (e.g. by cabinet) before GROUP BY to scope the breakdown to one area."
    },

    # ---- Large documents ----
    {
        "patterns": ["large document", "largest document", "biggest document", "large file", "big file", "by size"],
        "dql": "SELECT object_name, owner_name, r_full_content_size\nFROM dm_document\nWHERE r_full_content_size > 10485760\nORDER BY r_full_content_size DESC",
        "explanation": "Retrieves documents larger than 10 MB (10485760 bytes), ordered largest first. Useful for storage cleanup and capacity planning.",
        "risk": "Medium",
        "risk_reason": "Scans dm_document on a size filter — result size depends on how many large files exist.",
        "suggestion": "Adjust the byte threshold (e.g. 52428800 for 50 MB) to focus on the heaviest content."
    },

    # ---- Versions ----
    {
        "patterns": ["all version", "document version", "version history", "every version", "all versions of"],
        "dql": "SELECT object_name, r_version_label, r_modify_date, owner_name\nFROM dm_document (ALL)\nWHERE object_name = 'YourDocumentName'\nORDER BY r_modify_date",
        "explanation": "Retrieves every version of a document using the (ALL) version-scope hint. Without (ALL), DQL returns only the CURRENT version. Replace 'YourDocumentName' with the actual object name.",
        "risk": "Low",
        "risk_reason": "Scoped to a single named object across its versions — a small, bounded result.",
        "suggestion": "Use i_chronicle_id = '<chronicle id>' instead of object_name to track a document even after it is renamed."
    },

    # ---- Superusers / privileges ----
    {
        "patterns": ["superuser", "super user", "admin user", "administrator", "privileged user"],
        "dql": "SELECT user_name, user_login_name, user_privileges\nFROM dm_user\nWHERE user_privileges >= 16\nAND user_state = 0",
        "explanation": "Retrieves active users with Superuser privileges or higher. user_privileges: 0=none, 1=create type, 2=create cabinet, 4=create group, 8=sysadmin, 16=superuser.",
        "risk": "Low",
        "risk_reason": "Filtered by privilege level and active state — returns a small, security-relevant set.",
        "suggestion": "Review this list regularly for least-privilege compliance; values above 16 also include superuser rights."
    },

    # ---- Documents in a specific cabinet ----
    {
        "patterns": ["document in cabinet", "documents in cabinet", "document in folder", "documents in folder", "content in cabinet"],
        "dql": "SELECT object_name, owner_name, r_modify_date\nFROM dm_document\nWHERE FOLDER('/YourCabinet', DESCEND)\nORDER BY r_modify_date DESC",
        "explanation": "Retrieves all documents within a cabinet/folder and its sub-folders. FOLDER('/path', DESCEND) recurses; drop DESCEND to search only the immediate folder. Replace '/YourCabinet' with the real path.",
        "risk": "Medium",
        "risk_reason": "DESCEND walks the entire folder subtree — depth and breadth determine the result size.",
        "suggestion": "Remove DESCEND to limit results to the top level of the specified folder only."
    },

    # ---- Document count ----
    {
        "patterns": ["count document", "how many document", "number of document", "total document", "document count"],
        "dql": "SELECT COUNT(*) AS total_documents\nFROM dm_document",
        "explanation": "Returns the total number of CURRENT-version documents in the repository.",
        "risk": "Low",
        "risk_reason": "Aggregate query returns a single number — no large result set transferred.",
        "suggestion": "Use FROM dm_document (ALL) to count every version, not just current ones."
    },
    {
        "patterns": ["count user", "how many user", "number of user", "total user", "user count"],
        "dql": "SELECT COUNT(*) AS total_users\nFROM dm_user\nWHERE user_state = 0",
        "explanation": "Returns the number of active users in the repository.",
        "risk": "Low",
        "risk_reason": "Aggregate query — returns a single value.",
        "suggestion": "Remove the WHERE clause to count all users including inactive ones."
    },

    # ---- Jobs by status ----
    {
        "patterns": ["inactive job", "disabled job", "failed job", "job inactive"],
        "dql": "SELECT object_name, is_inactive, a_last_completion, a_current_status\nFROM dm_job\nWHERE is_inactive = TRUE\nORDER BY object_name",
        "explanation": "Lists all inactive (disabled) scheduled jobs along with their last completion status.",
        "risk": "Low",
        "risk_reason": "dm_job is a small system table and the result is filtered.",
        "suggestion": "Check a_current_status on active jobs (is_inactive = FALSE) to spot recent failures."
    },

    # ---- dm_format ----
    {
        "patterns": ["all format", "list format", "supported format", "file format", "dm_format"],
        "dql": "SELECT name, description, dos_extension, mime_type\nFROM dm_format\nORDER BY name",
        "explanation": "Lists all content formats registered in the repository, including their file extension and MIME type.",
        "risk": "Low",
        "risk_reason": "dm_format is a small reference table — safe to query in full.",
        "suggestion": "Add WHERE dos_extension = 'pdf' to look up the format definition for a specific extension."
    },

    # ---- Documents without content ----
    {
        "patterns": ["document without content", "no content", "empty document", "contentless", "zero size"],
        "dql": "SELECT object_name, owner_name, r_creation_date\nFROM dm_document\nWHERE r_content_size = 0\nORDER BY r_creation_date DESC",
        "explanation": "Retrieves document objects that have no primary content (content size of 0) — often placeholders or failed imports.",
        "risk": "Medium",
        "risk_reason": "Scans dm_document on a size filter — result size depends on the number of empty objects.",
        "suggestion": "Cross-check these against your import logs to identify failed ingestions."
    },

    # ---- dm_method ----
    {
        "patterns": ["all method", "list method", "server method", "dm_method"],
        "dql": "SELECT object_name, method_type, method_verb\nFROM dm_method\nORDER BY object_name",
        "explanation": "Lists all server methods (executable programs/scripts) registered in the repository.",
        "risk": "Low",
        "risk_reason": "dm_method is a small system table — safe to query without filters.",
        "suggestion": "Join with dm_job to see which methods are invoked by scheduled jobs."
    },

    # ---- Lifecycle / policy ----
    {
        "patterns": ["lifecycle", "all policy", "lifecycle policy", "dm_policy", "business policy"],
        "dql": "SELECT object_name, owner_name, state_name\nFROM dm_policy\nORDER BY object_name",
        "explanation": "Lists all lifecycle (business policy) definitions in the repository, including their state names.",
        "risk": "Low",
        "risk_reason": "dm_policy holds lifecycle templates — typically a small table.",
        "suggestion": "Query dm_sysobject WHERE r_policy_id = '<policy id>' to find objects attached to a lifecycle."
    },

    # ---- Registered (RDBMS) tables ----
    {
        "patterns": ["registered table", "all registered", "rdbms table", "dm_registered"],
        "dql": "SELECT object_name, table_name, owner_name\nFROM dm_registered\nORDER BY object_name",
        "explanation": "Lists external RDBMS tables registered with the repository so they can be queried via DQL.",
        "risk": "Low",
        "risk_reason": "dm_registered is a small metadata table.",
        "suggestion": "Once registered, you can SELECT directly from the underlying table_name in DQL."
    },

    # ---- Sysobject search by name ----
    {
        "patterns": ["object named", "search by name", "find by name", "name contains", "name like", "object name like"],
        "dql": "SELECT object_name, r_object_type, owner_name, r_modify_date\nFROM dm_sysobject\nWHERE object_name LIKE '%keyword%'\nORDER BY r_modify_date DESC",
        "explanation": "Searches every object type by name using a wildcard. dm_sysobject is the supertype of documents, folders, cabinets, and more. Replace 'keyword' with your search term.",
        "risk": "Medium",
        "risk_reason": "A leading-wildcard LIKE on dm_sysobject cannot use an index and scans broadly.",
        "suggestion": "Anchor the pattern ('keyword%' instead of '%keyword%') or narrow to a specific type for better performance."
    },

    # ---- Documents by type (subtype) ----
    {
        "patterns": ["document of type", "custom type", "object of type", "subtype", "r_object_type"],
        "dql": "SELECT object_name, r_object_type, owner_name\nFROM dm_document\nWHERE r_object_type = 'your_custom_type'\nORDER BY object_name",
        "explanation": "Retrieves documents of a specific (possibly custom) object type. Querying FROM dm_document already includes all of its subtypes; the WHERE narrows to one exact type.",
        "risk": "Medium",
        "risk_reason": "Filtered by type but unbounded otherwise — large if the type is common.",
        "suggestion": "Add a date or folder filter alongside r_object_type to bound the result set."
    },
]

# Fallback for unrecognized requests
FALLBACK = {
    "dql": "SELECT object_name, owner_name, r_creation_date\nFROM dm_sysobject\nWHERE object_name LIKE '%keyword%'\nORDER BY r_creation_date DESC",
    "explanation": "This is a generic template query on dm_sysobject — the base type for all Documentum objects. Replace 'keyword' with your search term. For more specific results, use a concrete object type like dm_document, dm_user, dm_group, or dm_workflow.",
    "risk": "Medium",
    "risk_reason": "Generic query on dm_sysobject — replace with a specific object type and filter for better performance.",
    "suggestion": "Specify the exact object type you need: dm_document, dm_user, dm_group, dm_acl, dm_workflow, dm_folder, dm_cabinet, dm_job, or dm_process."
}


# Filler phrases stripped before matching so they don't pollute the score.
_FILLER_RE = re.compile(
    r'\b(please|can you|could you|i need|i want|give me|find|get|retrieve|'
    r'fetch|show me|tell me|i would like|list out|pull up)\b'
)

# Low-information words. They stay searchable but don't count toward a
# pattern's score, so a generic pattern like "all user" can't outrank a
# specific one like "active user" just by sharing the word "all".
_STOPWORDS = {"all", "show", "list", "the", "a", "an", "of", "my", "me", "for"}

# Minimum fraction of a pattern's significant words that must be present.
_MATCH_THRESHOLD = 0.5


def _tokens(text: str) -> list:
    return re.findall(r"[a-z0-9]+", text.lower())


def _word_matches(pattern_word: str, tokens: list) -> bool:
    """Match a pattern word against input tokens, tolerating simple plurals."""
    pw = pattern_word.rstrip("s")
    return any(t == pattern_word or t.rstrip("s") == pw for t in tokens)


def _score(pattern: str, tokens: list):
    """Return (coverage, matched_count) for a pattern against input tokens."""
    words = pattern.lower().split()
    significant = [w for w in words if w not in _STOPWORDS] or words
    matched = sum(1 for w in significant if _word_matches(w, tokens))
    return matched / len(significant), matched


class DQLGenerator:
    """
    Offline DQL generator — uses keyword pattern matching against
    a built-in Documentum knowledge base. No API key required.
    """

    def generate_dql(self, user_request: str) -> dict:
        text = _FILLER_RE.sub("", user_request.lower()).strip()
        tokens = _tokens(text)

        best_match = None
        best_key = (0.0, 0)  # (coverage, matched_count)

        for entry in KNOWLEDGE_BASE:
            for pattern in entry["patterns"]:
                coverage, matched = _score(pattern, tokens)
                # Prefer higher coverage; break ties by more words matched,
                # so the most specific applicable pattern wins.
                if matched and (coverage, matched) > best_key:
                    best_key = (coverage, matched)
                    best_match = entry

        coverage = best_key[0]
        if best_match and coverage >= _MATCH_THRESHOLD:
            logger.info("Matched pattern (coverage %.2f) for: %s", coverage, user_request)
            return {
                "dql":         best_match["dql"],
                "explanation": best_match["explanation"],
                "risk":        best_match["risk"],
                "risk_reason": best_match["risk_reason"],
                "suggestion":  best_match["suggestion"],
            }

        logger.info("No pattern match for: %s — returning fallback", user_request)
        return dict(FALLBACK)


# Backward-compatible alias: earlier code imported this as ClaudeService.
ClaudeService = DQLGenerator
