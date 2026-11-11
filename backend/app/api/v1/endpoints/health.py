from fastapi import APIRouter

router = APIRouter()

@router.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "SAS-QA AI Backend Engine",
        "version": "1.0.0"
    }
