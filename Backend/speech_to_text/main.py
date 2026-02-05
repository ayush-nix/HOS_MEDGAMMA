import os
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import JSONResponse
from whisper_transcriber import transcribe_audio
from fastapi.middleware.cors import CORSMiddleware
from fastapi_offline import FastAPIOffline
app = FastAPIOffline(title="Whisper Speech-to-Text API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=True,
    allow_methods=["*"],  
    allow_headers=["*"],
)

@app.post("/api/speech-to-text/")
async def transcribe(file: UploadFile = File(...)):
    try:
        # Save uploaded file
        upload_dir = "uploads"
        os.makedirs(upload_dir, exist_ok=True)
        file_path = os.path.join(upload_dir, file.filename)

        with open(file_path, "wb") as f:
            f.write(await file.read())

        # Run transcription
        text, language = transcribe_audio(file_path)

        # Cleanup uploaded file
        try:
            os.remove(file_path)
        except Exception:
            pass
        print(language)
        print(text)
        return JSONResponse({
            "language": language,
            "data": {"text":text}
        })

    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"error": str(e)}
        )