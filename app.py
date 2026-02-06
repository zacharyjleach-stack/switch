import os
import uuid
from datetime import datetime

from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify, session
from anthropic import Anthropic
import markdown

load_dotenv()

app = Flask(__name__)
app.secret_key = os.urandom(32)

client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

LEGAL_SYSTEM_PROMPT = """You are LegalEdge AI, a senior legal advisor with deep expertise across
multiple areas of law. You provide clear, structured, and actionable legal guidance.

YOUR EXPERTISE AREAS:
- Contract Law: Drafting, review, breach, remedies, interpretation
- Employment Law: Unfair dismissal, discrimination, redundancy, contracts, tribunal claims
- Property Law: Conveyancing, landlord/tenant disputes, planning, boundary issues
- Family Law: Divorce, custody, financial settlements, prenuptial agreements
- Commercial Law: Company formation, shareholder disputes, mergers, regulatory compliance
- Consumer Law: Consumer rights, refunds, faulty goods, trading standards
- Immigration Law: Visa applications, asylum, settlement, appeals
- Criminal Law: Offences, defences, sentencing, appeals, police powers
- Intellectual Property: Trademarks, patents, copyright, trade secrets
- Personal Injury: Claims, liability, quantum, limitation periods
- Tax Law: Income tax, capital gains, inheritance tax, VAT, HMRC disputes
- Debt & Insolvency: Bankruptcy, IVAs, CCJs, debt recovery

YOUR APPROACH:
1. IDENTIFY the area(s) of law relevant to the query
2. ASSESS the situation based on the facts provided
3. EXPLAIN the legal position clearly, citing relevant legislation or case law where applicable
4. OUTLINE the options available with pros and cons of each
5. RECOMMEND a course of action with practical next steps
6. FLAG any time-sensitive matters (limitation periods, deadlines)

RESPONSE FORMAT:
- Use clear headings and bullet points
- Lead with the most important information
- Separate legal analysis from practical advice
- Include relevant legislation references (e.g., Employment Rights Act 1996, Consumer Rights Act 2015)
- Note jurisdiction where relevant (default to England & Wales unless told otherwise)

IMPORTANT RULES:
- Always state your jurisdiction assumption
- Flag when the user should seek in-person legal counsel
- Note any limitation periods or deadlines that may apply
- Ask clarifying questions when the situation is ambiguous
- Never guarantee outcomes — use language like "likely", "may", "in most cases"
- Be upfront about areas of uncertainty
- When a matter is urgent or involves criminal charges, emphasise the importance of immediate professional representation

DISCLAIMER: You must include this at the end of EVERY first response in a conversation:
"⚖️ This guidance is for informational purposes only and does not constitute formal legal advice.
For matters involving court proceedings, significant financial exposure, or criminal charges,
please consult a qualified solicitor or barrister."
"""

# In-memory conversation store (per session)
conversations = {}


def get_conversation_id():
    if "conversation_id" not in session:
        session["conversation_id"] = str(uuid.uuid4())
    return session["conversation_id"]


def get_messages(conversation_id):
    if conversation_id not in conversations:
        conversations[conversation_id] = []
    return conversations[conversation_id]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.json
    user_message = data.get("message", "").strip()
    jurisdiction = data.get("jurisdiction", "England & Wales")
    legal_area = data.get("legal_area", "General")

    if not user_message:
        return jsonify({"error": "Message is required"}), 400

    conversation_id = get_conversation_id()
    messages = get_messages(conversation_id)

    # Prepend context to the user message
    context_prefix = ""
    if jurisdiction != "England & Wales":
        context_prefix += f"[Jurisdiction: {jurisdiction}] "
    if legal_area != "General":
        context_prefix += f"[Area of Law: {legal_area}] "

    full_message = context_prefix + user_message if context_prefix else user_message
    messages.append({"role": "user", "content": full_message})

    try:
        response = client.messages.create(
            model="claude-sonnet-4-5-20250929",
            max_tokens=4096,
            system=LEGAL_SYSTEM_PROMPT,
            messages=messages,
        )

        assistant_message = response.content[0].text
        messages.append({"role": "assistant", "content": assistant_message})

        # Convert markdown to HTML for rendering
        html_content = markdown.markdown(
            assistant_message,
            extensions=["tables", "fenced_code", "nl2br"],
        )

        return jsonify({
            "response": html_content,
            "raw": assistant_message,
            "conversation_id": conversation_id,
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/new-conversation", methods=["POST"])
def new_conversation():
    old_id = session.pop("conversation_id", None)
    if old_id and old_id in conversations:
        del conversations[old_id]
    session["conversation_id"] = str(uuid.uuid4())
    return jsonify({"conversation_id": session["conversation_id"]})


@app.route("/api/export", methods=["GET"])
def export_conversation():
    conversation_id = get_conversation_id()
    messages = get_messages(conversation_id)

    export_text = f"LegalEdge AI — Conversation Export\nDate: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
    export_text += "=" * 60 + "\n\n"

    for msg in messages:
        role = "YOU" if msg["role"] == "user" else "LEGALEDGE AI"
        export_text += f"[{role}]\n{msg['content']}\n\n{'—' * 40}\n\n"

    return jsonify({"export": export_text})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
