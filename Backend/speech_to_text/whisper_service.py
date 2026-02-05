import os
import whisper
from pydub import AudioSegment
from whisper.tokenizer import LANGUAGES

def convert_to_wav(input_path: str) -> str:
    """Convert any audio format to WAV format if needed."""
    if input_path.lower().endswith('.wav'):
        return input_path

    try:
        temp_dir = os.path.join(os.path.dirname(input_path), 'temp')
        os.makedirs(temp_dir, exist_ok=True)

        output_path = os.path.join(
            temp_dir,
            os.path.splitext(os.path.basename(input_path))[0] + '.wav'
        )

        audio = AudioSegment.from_file(input_path)
        audio.export(output_path, format="wav")
        return output_path
    except Exception as e:
        raise RuntimeError(f"Failed to convert {input_path} to WAV: {e}")


def load_local_model():
    """Load Whisper model from local or download."""
    return whisper.load_model("medium", download_root="models")


# Load model once to avoid repeated downloads
model = load_local_model()


def transcribe_audio(file_path: str, output_path=None):
    """Transcribe an audio file and return text + language."""
    # Convert to WAV if needed
    wav_path = convert_to_wav(file_path)

    # Detect language
    initial_result = model.transcribe(wav_path, fp16=False)
    detected_lang = initial_result["language"]

    result = model.transcribe(
        wav_path,
        language=detected_lang,
        task="transcribe",
        fp16=False
    )

    text = result["text"].strip()
    language_code = result["language"]
    language_name = LANGUAGES.get(language_code, language_code)
    print("Detected Language:", language_name)

    # Save transcription to file if requested
    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(text)

    # Cleanup temp WAV if it was converted
    if wav_path != file_path:
        try:
            os.remove(wav_path)
        except Exception as e:
            print(f"[WARN] Could not delete temp WAV: {e}")

    # ✅ Return both text and language
    return text, language_name