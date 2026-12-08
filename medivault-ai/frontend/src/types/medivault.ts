export interface UserAccount {
  id: string;
  email: string;
  role: 'patient' | 'admin';
  full_name: string;
  email_verified: boolean;
}

export interface MedicalDocument {
  id: string;
  title: string;
  category: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  document_date: string;
  hospital_or_doctor: string;
  notes: string;
  tags: string[];
  processing_status: string;
  signed_download_url?: string;
  created_at: string;
}

export interface RetrievedRecordRef {
  record_type: string;
  record_id: string;
  date: string;
  title: string;
  excerpt: string;
}

export interface AssistantChatResponse {
  conversation_id: string;
  message_id: string;
  reply: string;
  emergency_flagged: boolean;
  analysis_mode: string;
  history_authorized: boolean;
  retrieved_records: RetrievedRecordRef[];
  structured_response: {
    emergency_escalation: boolean;
    verified_historical_records: RetrievedRecordRef[];
    user_reported_symptoms: string;
    follow_up_questions: string[];
    possible_causes_cautious: string[];
    warning_signs: string[];
    recommended_care_level: string;
    missing_information: string[];
    doctor_summary: string;
  };
}
