# Database schema (PostgreSQL 16+ with pgvector)

Generated from the SQLAlchemy models by `scripts/gen_db_docs.py`; migrations:
`apps/api/alembic/versions/0001_initial.py` (application) and `0002_knowledge_base.py`
(knowledge base, catalogue, traces, external-API cache, pgvector HNSW index) and
`0003_scholarship_discovery.py` (search catalogue; kept apart from the academic corpus). Every table with
`user_id` belongs to one account; the API filters by the signed-in owner (verified for
documents and the tracker: another account receives 404 / sees nothing).

## Application (accounts, profiles, documents, analyses)

### `analyses`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `scholarship_id` | VARCHAR(36) | no | → `scholarships.id` |
| `status` | VARCHAR(30) | no |  |
| `progress` | INTEGER | no |  |
| `error` | TEXT | yes |  |
| `version` | INTEGER | no |  |
| `snapshot` | JSON | no |  |
| `result` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `analysis_gaps`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `analysis_id` | VARCHAR(36) | no | indexed → `analyses.id` |
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `analysis_strengths`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `analysis_id` | VARCHAR(36) | no | indexed → `analyses.id` |
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `audit_logs`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `action` | VARCHAR(100) | no |  |
| `resource_id` | VARCHAR(100) | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `auth_tokens`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `token_hash` | VARCHAR(64) | no | unique |
| `purpose` | VARCHAR(30) | no |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `chat_messages`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `analysis_id` | VARCHAR(36) | no | indexed → `analyses.id` |
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `chat_threads`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `analysis_id` | VARCHAR(36) | no | indexed → `analyses.id` |
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `criterion_evaluations`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `analysis_id` | VARCHAR(36) | no | indexed → `analyses.id` |
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `document_chunks`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `document_id` | VARCHAR(36) | yes | → `documents.id` |
| `scholarship_id` | VARCHAR(36) | yes | → `scholarships.id` |
| `text` | TEXT | no |  |
| `page` | INTEGER | no |  |
| `section` | VARCHAR(200) | no |  |
| `embedding` | VECTOR(1536) | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `document_facts`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `document_id` | VARCHAR(36) | no | → `documents.id` |
| `key` | VARCHAR(80) | no |  |
| `value` | JSON | yes |  |
| `original_value` | JSON | yes |  |
| `page` | INTEGER | no |  |
| `snippet` | TEXT | no |  |
| `confidence` | FLOAT | no |  |
| `verified` | BOOLEAN | no |  |
| `corrected_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `document_pages`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `document_id` | VARCHAR(36) | no | → `documents.id` |
| `page` | INTEGER | no |  |
| `text` | TEXT | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `documents`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `document_type` | VARCHAR(60) | no |  |
| `filename` | VARCHAR(255) | no |  |
| `storage_key` | VARCHAR(500) | no |  |
| `file_size` | INTEGER | no |  |
| `mime_type` | VARCHAR(120) | no |  |
| `status` | VARCHAR(30) | no |  |
| `progress` | INTEGER | no |  |
| `error` | TEXT | yes |  |
| `parsed_text` | TEXT | no |  |
| `extraction` | JSON | no |  |
| `page_count` | INTEGER | no |  |
| `version` | INTEGER | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `education_records`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `experience_records`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `fit_scores`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `analysis_id` | VARCHAR(36) | no | indexed → `analyses.id` |
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `recommendations`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `analysis_id` | VARCHAR(36) | no | indexed → `analyses.id` |
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `research_records`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `roadmap_tasks`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `status` | VARCHAR(30) | no |  |
| `analysis_id` | VARCHAR(36) | no | indexed → `analyses.id` |
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `scholarship_requirements`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `scholarship_id` | VARCHAR(36) | no | indexed → `scholarships.id` |
| `data` | JSON | no |  |
| `admin_verified` | BOOLEAN | no |  |
| `version` | INTEGER | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `scholarship_sources`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `scholarship_id` | VARCHAR(36) | no | → `scholarships.id` |
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `scholarships`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `name` | VARCHAR(250) | no |  |
| `data` | JSON | no |  |
| `source_text` | TEXT | no |  |
| `source_url` | TEXT | yes |  |
| `source_document_id` | VARCHAR(36) | yes |  |
| `source_type` | VARCHAR(80) | no |  |
| `source_last_checked` | TIMESTAMP WITH TIME ZONE | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `status` | VARCHAR(30) | no |  |
| `error` | TEXT | yes |  |
| `active` | BOOLEAN | no |  |
| `version` | INTEGER | no |  |
| `weights` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `sessions`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `token_hash` | VARCHAR(64) | no | unique indexed |
| `csrf_token` | VARCHAR(128) | no |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `simulation_runs`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `analysis_id` | VARCHAR(36) | no | indexed → `analyses.id` |
| `data` | JSON | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `skills`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `name` | VARCHAR(120) | no | unique |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `user_profiles`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `data` | JSON | no |  |
| `version` | INTEGER | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `user_skills`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `skill_id` | VARCHAR(36) | no | → `skills.id` |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `users`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `name` | VARCHAR(120) | no |  |
| `email` | VARCHAR(254) | no | unique indexed |
| `password_hash` | TEXT | no |  |
| `role` | VARCHAR(20) | no |  |
| `email_verified` | BOOLEAN | no |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

## Scholarship discovery (search, sources, saved items)

### `discovery_scholarships`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `slug` | VARCHAR(160) | no | unique |
| `dedupe_key` | VARCHAR(300) | no | unique |
| `source_key` | VARCHAR(40) | no | indexed |
| `name` | VARCHAR(300) | no |  |
| `data` | JSON | no |  |
| `opens` | DATE | yes |  |
| `deadline` | DATE | yes |  |
| `last_verified` | DATE | no |  |
| `last_checked_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `active` | BOOLEAN | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `discovery_sources`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `key` | VARCHAR(40) | no | unique |
| `version` | VARCHAR(80) | no |  |
| `status` | VARCHAR(30) | no |  |
| `message` | TEXT | no |  |
| `item_count` | INTEGER | no |  |
| `last_run_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `last_success_at` | TIMESTAMP WITH TIME ZONE | yes |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `discovery_tracking`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `discovery_id` | VARCHAR(36) | no | → `discovery_scholarships.id` |
| `status` | VARCHAR(30) | no |  |
| `notes` | TEXT | no |  |
| `checklist` | JSON | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

## Knowledge base and retrieval (pgvector)

### `eval_runs`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `experiment` | VARCHAR(80) | no | indexed |
| `config` | JSON | no |  |
| `metrics` | JSON | no |  |
| `n_cases` | INTEGER | no |  |
| `results_path` | TEXT | no |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `external_api_cache`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `provider` | VARCHAR(40) | no |  |
| `cache_key` | VARCHAR(300) | no |  |
| `payload` | JSON | no |  |
| `fetched_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `kb_chunks`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `document_id` | VARCHAR(36) | no | indexed → `kb_documents.id` |
| `strategy` | VARCHAR(40) | no |  |
| `strategy_config` | JSON | no |  |
| `embedding_model` | VARCHAR(120) | no |  |
| `chunk_index` | INTEGER | no |  |
| `text` | TEXT | no |  |
| `context_header` | TEXT | no |  |
| `page_start` | INTEGER | no |  |
| `page_end` | INTEGER | no |  |
| `section` | VARCHAR(300) | no |  |
| `token_count` | INTEGER | no |  |
| `embedding` | VECTOR(384) | no |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `kb_documents`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `source_key` | VARCHAR(120) | no | indexed |
| `title` | VARCHAR(300) | no |  |
| `institution` | VARCHAR(200) | no |  |
| `program` | VARCHAR(120) | no | indexed |
| `source_url` | TEXT | no |  |
| `publication_date` | VARCHAR(40) | yes |  |
| `retrieved_at` | DATE | no |  |
| `version_label` | VARCHAR(60) | no |  |
| `doc_format` | VARCHAR(10) | no |  |
| `sha256` | VARCHAR(64) | no | unique |
| `page_count` | INTEGER | no |  |
| `meaningful_pages` | INTEGER | no |  |
| `is_current` | BOOLEAN | no |  |
| `supersedes_key` | VARCHAR(120) | yes |  |
| `license_note` | TEXT | no |  |
| `meta` | JSON | no |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `kb_pages`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `document_id` | VARCHAR(36) | no | indexed → `kb_documents.id` |
| `page` | INTEGER | no |  |
| `section` | VARCHAR(300) | no |  |
| `text` | TEXT | no |  |
| `char_count` | INTEGER | no |  |
| `is_meaningful` | BOOLEAN | no |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `rag_traces`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `user_id` | VARCHAR(36) | yes | indexed → `users.id` |
| `question` | TEXT | no |  |
| `config` | JSON | no |  |
| `trace` | JSON | no |  |
| `latency_ms` | INTEGER | no |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

## Structured scholarship catalogue

### `catalog_funding`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `scholarship_id` | VARCHAR(36) | no | indexed → `catalog_scholarships.id` |
| `item` | VARCHAR(200) | no |  |
| `degree_level` | VARCHAR(30) | yes |  |
| `amount` | FLOAT | yes |  |
| `currency` | VARCHAR(3) | yes |  |
| `period` | VARCHAR(30) | no |  |
| `note` | TEXT | no |  |
| `source_page` | INTEGER | no |  |
| `source_quote` | TEXT | no |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `catalog_requirements`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `scholarship_id` | VARCHAR(36) | no | indexed → `catalog_scholarships.id` |
| `kind` | VARCHAR(30) | no | indexed |
| `label` | VARCHAR(300) | no |  |
| `degree_level` | VARCHAR(30) | yes |  |
| `operator` | VARCHAR(10) | yes |  |
| `value_num` | FLOAT | yes |  |
| `value_text` | TEXT | yes |  |
| `scale` | FLOAT | yes |  |
| `mandatory` | BOOLEAN | no |  |
| `source_page` | INTEGER | no |  |
| `source_quote` | TEXT | no |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `catalog_scholarships`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `slug` | VARCHAR(120) | no | unique |
| `name` | VARCHAR(250) | no |  |
| `provider` | VARCHAR(250) | no |  |
| `host_country` | VARCHAR(2) | no | indexed |
| `degree_levels` | JSON | no |  |
| `cycle` | VARCHAR(40) | no |  |
| `application_opens` | DATE | yes |  |
| `application_deadline` | DATE | yes |  |
| `deadline_note` | TEXT | no |  |
| `official_url` | TEXT | no |  |
| `source_key` | VARCHAR(120) | no |  |
| `summary` | TEXT | no |  |
| `eligible_nationalities` | JSON | no |  |
| `nationality_rule` | TEXT | no |  |
| `verified` | BOOLEAN | no |  |
| `synthetic` | BOOLEAN | no |  |
| `last_verified_at` | DATE | no |  |
| `host_university_id` | VARCHAR(36) | yes | → `universities.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `saved_scholarships`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `scholarship_id` | VARCHAR(36) | no | → `catalog_scholarships.id` |
| `status` | VARCHAR(30) | no |  |
| `notes` | TEXT | no |  |
| `checklist` | JSON | no |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | no |  |
| `user_id` | VARCHAR(36) | no | indexed → `users.id` |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

### `universities`

| Column | Type | Null | Key / reference |
|---|---|---|---|
| `name` | VARCHAR(250) | no | unique |
| `country_code` | VARCHAR(2) | no | indexed |
| `city` | VARCHAR(120) | yes |  |
| `website` | TEXT | yes |  |
| `ror_id` | VARCHAR(60) | yes |  |
| `openalex_id` | VARCHAR(60) | yes |  |
| `id` | VARCHAR(36) | no | PK |
| `created_at` | TIMESTAMP WITH TIME ZONE | no |  |

