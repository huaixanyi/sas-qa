from typing import Optional, List
from pydantic import BaseModel, Field

class DocumentUploadResponse(BaseModel):
    """文档上传成功响应模型"""
    docId: str = Field(..., description="文档唯一标识 ID")
    fileName: str = Field(..., description="原始文件名")
    fileExt: str = Field(..., description="文件扩展名")
    fileSizeBytes: int = Field(..., description="文件字节大小")
    fileSizeStr: str = Field(..., description="格式化文件大小 (如 1.2 MB)")
    fileHash: str = Field(..., description="文件的 SHA-256 校验哈希")
    mimeType: str = Field(..., description="检测到的文件 MIME 类型")
    status: str = Field("uploaded", description="文档当前生命周期状态")
    isDuplicate: bool = Field(False, description="是否命中已有文档哈希 (秒传)")
    uploadTime: str = Field(..., description="上传时间戳")
    recordId: Optional[str] = Field(None, description="预分配或关联的问卷记录 ID")
    downloadUrl: str = Field(..., description="文件原件下载 URL")
    parseUrl: Optional[str] = Field(None, description="触发 AI 解析的 URL")

class DocumentDetailResponse(BaseModel):
    """文档详情元信息响应模型"""
    id: str
    fileName: str
    fileExt: str
    fileSizeBytes: int
    fileSizeStr: str
    fileHash: str
    mimeType: str
    status: str
    isDuplicate: bool
    recordId: Optional[str] = None
    createdAt: str
    updatedAt: str
    downloadUrl: str

class DocumentListResponse(BaseModel):
    """文档列表分页响应模型"""
    total: int = Field(..., description="总文档数")
    items: List[DocumentDetailResponse] = Field(..., description="文档列表")

class DocumentDeleteResponse(BaseModel):
    """文档删除结果响应模型"""
    docId: str
    success: bool
    message: str
