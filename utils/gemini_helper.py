import os
import google.generativeai as genai
import json
from dotenv import load_dotenv

def setup_gemini():
    load_dotenv(override=True)
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set in environment.")
    genai.configure(api_key=api_key)

def upload_to_gemini(file_path, mime_type=None):
    setup_gemini()
    print(f"Uploading file to Gemini: {file_path}")
    gemini_file = genai.upload_file(file_path, mime_type=mime_type)
    return gemini_file

def _get_model():
    # Use standard flash model for multimodal input
    return genai.GenerativeModel('gemini-2.5-flash')

def transcribe_file(gemini_file_name, context="", language="Default"):
    setup_gemini()
    model = _get_model()
    gemini_file = genai.get_file(gemini_file_name)
    prompt = "Provide a verbatim transcript of the speech in this file. Output just the transcript text without any extra conversational filler."
    if context:
        prompt += f"\n\nContext provided by user: {context}"
    if language and language != "Default":
        prompt += f"\n\nGenerate the response in {language} language."
    response = model.generate_content([gemini_file, prompt])
    return response.text

def diarize_file(gemini_file_name, context="", language="Default"):
    setup_gemini()
    model = _get_model()
    gemini_file = genai.get_file(gemini_file_name)
    prompt = "Provide a speaker-diarized transcript of this file. Format each line as 'Speaker [Number/Name]: [Text]'. Do not include anything else."
    if context:
        prompt += f"\n\nContext provided by user: {context}"
    if language and language != "Default":
        prompt += f"\n\nGenerate the response in {language} language."
    response = model.generate_content([gemini_file, prompt])
    return response.text

def summarize_content(gemini_file_name, context="", language="Default", summary_length="Detailed", summary_type="Paragraph"):
    setup_gemini()
    # Use pro for heavier reasoning if preferred, flash is usually fine
    model = genai.GenerativeModel('gemini-2.5-flash', generation_config={"response_mime_type": "application/json"})
    gemini_file = genai.get_file(gemini_file_name)
    
    prompt = f"""
    Analyze the conversation or document in this file. Provide a response in valid JSON format with exactly these four keys:
    1. "summary": A {summary_length} overview of the entire content formatted as {summary_type}.
    2. "key_insights": A list of 3-5 bullet points strings containing the most important takeaways or decisions.
    3. "metrics": An object with 3 keys: "Engagement" (0-100), "Clarity" (0-100), "Sentiment" (0-100) representing your subjective scoring of this interaction.
    4. "emotion_keywords": An object extracting top emotion keywords from the conversation formatted precisely as:
        {{
            "positive": ["word1", "word2"],
            "negative": ["word3"],
            "neutral": ["word4"]
        }}
    
    Ensure the JSON is perfectly valid.
    """
    if context:
        prompt += f"\n\nContext provided by user: {context}"
    if language and language != "Default":
        prompt += f"\n\nGenerate the response in {language} language."
        
    response = model.generate_content([gemini_file, prompt])
    try:
        return json.loads(response.text)
    except json.JSONDecodeError:
        # Fallback if model fails to output clean JSON
        return {
            "summary": "Failed to parse summary as JSON.",
            "key_insights": [response.text]
        }
