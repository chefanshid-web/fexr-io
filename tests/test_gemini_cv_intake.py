import pytest
from bots.questionnaire_bot import QuestionnaireBot
from models import User, Profile

def test_dynamic_5_questions_generation(db_session):
    bot = QuestionnaireBot(db_session)
    questions = bot.get_intake_questions(target_role="Chef De Partie", skills=["HACCP", "Fine Dining"])
    assert len(questions) == 5, f"Expected exactly 5 dynamic questions, got {len(questions)}"
    assert all("id" in q and "text" in q and "type" in q for q in questions)
    # Check that achievement and skills questions are included
    q_texts = " ".join([q["text"].lower() for q in questions])
    assert "achievement" in q_texts or "impact" in q_texts
    assert "skills" in q_texts or "certifications" in q_texts or "competencies" in q_texts

def test_process_answers_saves_photo_data(db_session):
    bot = QuestionnaireBot(db_session)
    user = User(email="chef.candidate@gmail.com", credits=0)
    db_session.add(user)
    db_session.commit()
    
    answers = {
        "first_name": "Hamdan",
        "last_name": "Al-Falasi",
        "photo_data": "data:image/jpeg;base64,/9j/4AAQSkZJRg==",
        "skills": "Culinary Management, HACCP, Cost Control",
        "experience": "Sous Chef at Burj Al Arab (4 years)",
        "education": "Diploma in Culinary Arts"
    }
    profile = bot.process_answers(user, answers)
    db_session.commit()
    db_session.refresh(profile)
    
    assert profile.photo_data == "data:image/jpeg;base64,/9j/4AAQSkZJRg=="
    assert profile.first_name == "Hamdan"
