"""Admin dashboard (FR-24 to FR-39, SDS Fig 7)."""
import streamlit as st
import bcrypt
import sqlite3
import pandas as pd
from datetime import date, datetime
import config
from chatbot.kb_store import (
    add_document, add_from_file, edit_document, retire_document, 
    list_documents, delete_document, restore_document
)
from chatbot.database import get_connection
from chatbot.cache import get_cache
from chatbot.bootstrap import ensure_db
ensure_db()

# --- Auth ---
def check_login(username, password):
    with get_connection() as conn:
        row = conn.execute("SELECT admin_id, password_hash, failed_attempts FROM ADMIN_ACCOUNT WHERE username = ?", (username,)).fetchone()
        if not row:
            return None
        
        admin_id, pw_hash, failed = row
        if failed >= config.MAX_FAILED_LOGINS:
            st.error("Account locked due to too many failed attempts.")
            return None
            
        if bcrypt.checkpw(password.encode('utf-8'), pw_hash.encode('utf-8')):
            conn.execute("UPDATE ADMIN_ACCOUNT SET failed_attempts = 0, last_login_at = CURRENT_TIMESTAMP WHERE admin_id = ?", (admin_id,))
            conn.commit()
            return admin_id
        else:
            conn.execute("UPDATE ADMIN_ACCOUNT SET failed_attempts = failed_attempts + 1 WHERE admin_id = ?", (admin_id,))
            conn.commit()
            return None

def change_password(admin_id, current_pw, new_pw):
    with get_connection() as conn:
        row = conn.execute("SELECT password_hash FROM ADMIN_ACCOUNT WHERE admin_id = ?", (admin_id,)).fetchone()
        if not bcrypt.checkpw(current_pw.encode('utf-8'), row[0].encode('utf-8')):
            return False, "Current password is incorrect."
        new_hash = bcrypt.hashpw(new_pw.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        conn.execute("UPDATE ADMIN_ACCOUNT SET password_hash = ? WHERE admin_id = ?", (new_hash, admin_id))
        conn.commit()
        return True, "Password updated successfully!"

# Session state
if "admin_id" not in st.session_state:
    st.session_state.admin_id = None
if "form_key" not in st.session_state:
    st.session_state.form_key = 0

# Login Screen
if st.session_state.admin_id is None:
    st.title("🔐 Admin Login")
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log In")
        
        if submitted:
            aid = check_login(username, password)
            if aid:
                st.session_state.admin_id = aid
                st.session_state.admin_menu = "Documents"
                st.rerun()
            else:
                st.error("Incorrect username or password.")
    st.stop()

# --- Main Dashboard ---
st.sidebar.title("Admin Menu")
menu = st.sidebar.radio("Go to", ["Documents", "Analytics", "Security", "Log Out"], key="admin_menu")
if menu == "Log Out":
    st.session_state.admin_id = None
    st.rerun()

# 1. Documents View
elif menu == "Documents":
    st.title("📚 Knowledge Base Documents")
    
    # --- ADD DOCUMENT ---
    with st.expander("➕ Add New Document"):
        with st.form(key=f"add_doc_{st.session_state.form_key}"):
            title = st.text_input("Title")
            category = st.text_input("Category (e.g., Fees, Exams)")
            office = st.text_input("Responsible Office")
            source = st.text_input("Source Reference (optional)")
            review = st.date_input("Review Date", value=date.today())
            
            upload = st.file_uploader("Upload file (TXT, PDF, DOCX)", type=["txt", "pdf", "docx"])
            paste = st.text_area("...OR paste text here", height=150)
            
            if st.form_submit_button("Add Document"):
                if not title or not category or not office:
                    st.error("Title, Category, and Office are required.")
                else:
                    try:
                        if upload:
                            import tempfile, os
                            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(upload.name)[1]) as tmp:
                                tmp.write(upload.getbuffer())
                                tmp_path = tmp.name
                            add_from_file(tmp_path, title=title, category=category, responsible_office=office, source_reference=source, review_date=str(review), admin_id=st.session_state.admin_id)
                            os.unlink(tmp_path)
                        elif paste:
                            add_document(title=title, category=category, responsible_office=office, source_reference=source, review_date=str(review), content=paste, admin_id=st.session_state.admin_id)
                        else:
                            st.error("Please upload a file or paste text.")
                            st.stop()
                        
                        get_cache().invalidate()
                        st.success("Document added and indexed successfully!")
                        st.session_state.form_key += 1  
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error: {e}")

    # --- LIST AND MANAGE DOCUMENTS ---
    docs = list_documents()
    if not docs:
        st.info("No documents in the knowledge base yet.")
    else:
        df = pd.DataFrame(docs)
        st.dataframe(df, use_container_width=True)
        
        st.subheader("Manage Document")
        doc_options = {f"{d['document_id']} - {d['title']} ({d['status']})": d for d in docs}
        selected_label = st.selectbox("Select Document to Manage", list(doc_options.keys()))
        selected_doc = doc_options[selected_label]
        doc_id = selected_doc["document_id"]
        
        # Fetch the full text content from the DB so we can edit it
        with get_connection() as conn:
            full_doc = conn.execute("SELECT content FROM KNOWLEDGE_DOCUMENT WHERE document_id = ?", (doc_id,)).fetchone()
            current_content = full_doc["content"] if full_doc and full_doc["content"] else ""

        # --- RESTORE SECTION (If it's retired) ---
        if selected_doc["status"] == "retired":
            st.warning("This document is currently RETIRED and will not be used by the chatbot.")
            if st.button("♻️ Restore to Active"):
                restore_document(doc_id, admin_id=st.session_state.admin_id)
                get_cache().invalidate()
                st.success("Document restored to active!")
                st.rerun()

        # --- EDIT SECTION ---
        with st.expander("✏️ Edit Document (Full Text & Metadata)", expanded=False):
            with st.form(f"edit_form_{doc_id}"):
                new_title = st.text_input("Title", value=selected_doc['title'])
                new_category = st.text_input("Category", value=selected_doc['category'])
                new_office = st.text_input("Responsible Office", value=selected_doc['responsible_office'])
                new_source = st.text_input("Source Reference", value=selected_doc.get('source_reference', ''))
                
                try:
                    curr_date = datetime.strptime(str(selected_doc['review_date'])[:10], "%Y-%m-%d").date()
                except:
                    curr_date = date.today()
                new_date = st.date_input("Review Date", value=curr_date)
                
                new_content = st.text_area("Document Content (Edit Text Directly)", value=current_content, height=300)
                
                if st.form_submit_button("Save All Changes"):
                    edit_document(
                        doc_id, 
                        admin_id=st.session_state.admin_id,
                        title=new_title, 
                        category=new_category, 
                        responsible_office=new_office, 
                        source_reference=new_source,
                        review_date=str(new_date),
                        content=new_content
                    )
                    get_cache().invalidate()
                    st.success("Document completely updated and re-indexed!")
                    st.rerun()

        # --- RETIRE & DELETE ---
        st.markdown("---")
        col1, col2 = st.columns(2)
        
        with col1:
            if selected_doc["status"] == "active":
                if st.button("🗄️ Retire Document (Archive)"):
                    retire_document(doc_id, admin_id=st.session_state.admin_id)
                    get_cache().invalidate()
                    st.success("Document archived.")
                    st.rerun()
            else:
                st.caption("Document is already retired.")
        
        with col2:
            with st.popover("⚠️ Permanent Delete"):
                st.warning("This will permanently remove the document and its text chunks.")
                confirm = st.checkbox(f"I confirm I want to delete ID {doc_id}")
                if st.button("Delete Permanently", type="primary", disabled=not confirm):
                    try:
                        delete_document(doc_id, admin_id=st.session_state.admin_id)
                        get_cache().invalidate()
                        st.success("Permanently deleted.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error: {e}")

# 2. Analytics View
elif menu == "Analytics":
    st.title("📊 Analytics")
    with get_connection() as conn:
        # General stats
        total = conn.execute("SELECT COUNT(*) FROM QUERY_LOG").fetchone()[0]
        answered = conn.execute("SELECT COUNT(*) FROM QUERY_LOG WHERE outcome = 'answered'").fetchone()[0]
        declined = conn.execute("SELECT COUNT(*) FROM QUERY_LOG WHERE outcome = 'declined'").fetchone()[0]
        cached = conn.execute("SELECT COUNT(*) FROM QUERY_LOG WHERE outcome = 'cached'").fetchone()[0]
        errors = conn.execute("SELECT COUNT(*) FROM QUERY_LOG WHERE outcome = 'error'").fetchone()[0]

        # Resolution rate (answered + cached served without staff referral)
        resolved = answered + cached
        resolution_rate = (resolved / total * 100) if total else 0.0

        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("Total Queries", total)
        col2.metric("Answered", answered)
        col3.metric("Cached", cached)
        col4.metric("Declined", declined)
        col5.metric("Errors", errors)

        st.metric("Resolution Rate (Answered + Cached)", f"{resolution_rate:.1f}%")

        # Outcome breakdown chart
        st.subheader("Outcome Breakdown")
        outcome_rows = conn.execute(
            "SELECT outcome, COUNT(*) as c FROM QUERY_LOG GROUP BY outcome ORDER BY c DESC"
        ).fetchall()
        if outcome_rows:
            st.bar_chart(pd.DataFrame(outcome_rows, columns=["Outcome", "Count"]).set_index("Outcome"))
        else:
            st.write("No outcome data yet.")

        # Top Topics
        st.subheader("Top 10 Topics")
        topics = conn.execute("SELECT topic_category, COUNT(*) as c FROM QUERY_LOG WHERE topic_category IS NOT NULL GROUP BY topic_category ORDER BY c DESC LIMIT 10").fetchall()
        if topics:
            st.bar_chart(pd.DataFrame(topics, columns=["Topic", "Count"]).set_index("Topic"))
        else:
            st.write("No topic data yet.")

        # Cached (repeated) questions
        st.subheader("Most Frequently Cached Questions")
        cached_q = conn.execute(
            "SELECT question_anonymised, COUNT(*) as hits FROM QUERY_LOG "
            "WHERE outcome = 'cached' GROUP BY question_anonymised ORDER BY hits DESC LIMIT 20"
        ).fetchall()
        if cached_q:
            st.dataframe(pd.DataFrame(cached_q, columns=["Anonymised Question", "Cache Hits"]), use_container_width=True)
        else:
            st.write("No cached questions yet.")

        # Unanswered Questions
        st.subheader("Unanswered (Declined) Questions")
        unans = conn.execute("SELECT timestamp, question_anonymised FROM QUERY_LOG WHERE outcome = 'declined' ORDER BY timestamp DESC LIMIT 50").fetchall()
        if unans:
            st.dataframe(pd.DataFrame(unans, columns=["Date", "Anonymised Question"]), use_container_width=True)
        else:
            st.write("No unanswered questions.")

        # Export
        st.subheader("Export Data")
        all_logs = conn.execute("SELECT * FROM QUERY_LOG").fetchall()
        if all_logs:
            df_logs = pd.DataFrame([dict(r) for r in all_logs])
            st.download_button("📥 Download Query Log (CSV)", df_logs.to_csv(index=False).encode('utf-8'), "query_log.csv", "text/csv")

# 3. Security / Password Change View
elif menu == "Security":
    st.title("🔐 Change Password")
    with st.form("pw_form"):
        curr = st.text_input("Current Password", type="password")
        new1 = st.text_input("New Password", type="password")
        new2 = st.text_input("Confirm New Password", type="password")
        if st.form_submit_button("Update Password"):
            if new1 != new2:
                st.error("New passwords do not match.")
            elif len(new1) < 6:
                st.error("Password must be at least 6 characters.")
            else:
                ok, msg = change_password(st.session_state.admin_id, curr, new1)
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)