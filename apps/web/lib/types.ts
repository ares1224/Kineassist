export type UserRole = "kine" | "admin";

export interface User {
  id: string;
  email: string;
  display_name: string;
  role: UserRole;
  is_active: boolean;
  is_approved: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export type DocumentationLevel = "solid" | "partial" | "insufficient" | "contradictory";

export interface Citation {
  ref: number;
  document_id: string;
  document_title: string;
  organization: string | null;
  year: number | null;
  section: string | null;
  page: number | null;
  excerpt: string;
  official_url: string | null;
}

export type MessageStatus = "pending" | "generating" | "completed" | "failed";

export interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  documentation_level: DocumentationLevel | null;
  citations: Citation[] | null;
  status?: MessageStatus;
  created_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export interface PiiMatchPreview {
  category: string;
  tag: string;
  excerpt: string;
}

export interface PiiPreviewResult {
  risk_level: "none" | "low" | "medium" | "high";
  blocked: boolean;
  matches: PiiMatchPreview[];
  cleaned_preview: string | null;
}

export type DocumentStatus =
  | "discovered"
  | "metadata_pending"
  | "downloaded"
  | "parsed"
  | "quality_check"
  | "clinical_review"
  | "draft"
  | "validated"
  | "indexed"
  | "rejected"
  | "duplicate"
  | "retracted"
  | "unverifiable"
  | "licence_blocked"
  | "parsing_failed"
  | "outdated"
  | "archived";

export type EvidenceLevel = "high" | "moderate" | "low" | "expert_opinion" | "unknown";

export type SourcePriorityLevel =
  | "a_institutional"
  | "b_evidence_synthesis"
  | "c_physiotherapy_specialized"
  | "d_individual_study"
  | "e_consensus_expert"
  | "unknown";

export type SourceCategory =
  | "institutional"
  | "evidence_synthesis"
  | "physiotherapy_specialized"
  | "individual_study"
  | "consensus_expert"
  | "other";

export interface TrustedDomain {
  id: string;
  domain: string;
  organization_name: string;
  source_category: SourceCategory;
  trust_level: SourcePriorityLevel;
  country: string | null;
  specialties: string[] | null;
  is_active: boolean;
  requires_manual_review: boolean;
}

export interface PubMedCandidate {
  pmid: string;
  title: string;
  abstract: string | null;
  authors: string[];
  journal: string | null;
  publication_year: number | null;
  publication_date: string | null;
  publication_types: string[];
  doi: string | null;
  is_retracted: boolean;
  has_correction: boolean;
  full_text_available: boolean;
  pubmed_url: string;
  is_review_or_meta_analysis: boolean;
  is_randomized_controlled_trial: boolean;
  already_imported: boolean;
}

export interface KnowledgeSource {
  id: string;
  name: string;
  organization_type: string | null;
  country_or_jurisdiction: string | null;
  website: string | null;
}

export interface KnowledgeDocument {
  id: string;
  source_id: string;
  title: string;
  author: string | null;
  specialty: string;
  anatomical_region: string | null;
  population: string | null;
  pathology: string | null;
  document_type: string | null;
  evidence_level: EvidenceLevel;
  publication_date: string | null;
  last_reviewed_date: string | null;
  version_label: string | null;
  language: string;
  territory: string | null;
  official_url: string | null;
  license_note: string | null;
  status: DocumentStatus;
  extraction_warning: string | null;
  checksum: string;
  created_at: string;
  chunk_count: number;
}

export interface KnowledgeChunk {
  id: string;
  section_title: string | null;
  page_number: number | null;
  chunk_index: number;
  content: string;
  token_count: number;
}

export interface AdminUser {
  id: string;
  email: string;
  display_name: string;
  role: string;
  is_active: boolean;
  is_approved: boolean;
  created_at: string;
}
