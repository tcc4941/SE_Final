from fastapi import FastAPI, Depends, HTTPException, status, File, UploadFile
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, Text, Boolean, Float
from sqlalchemy.orm import sessionmaker, Session, relationship, declarative_base
from pydantic import BaseModel
from typing import List, Optional
from passlib.context import CryptContext
from jose import JWTError, jwt
from datetime import datetime, timedelta
import shutil
import os

# 資料庫設定
SQLALCHEMY_DATABASE_URL = "postgresql://postgres:123456@localhost:5432/job_platform"

# JWT 設定
SECRET_KEY = "your_super_secret_key_here"  # 請隨意修改這串亂碼
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

# 資料庫初始設定
engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# 工具設定(密碼加密與 OAuth2)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

# 資料庫模型 (Models)
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    
    projects_owned = relationship("Project", back_populates="owner")
    proposals = relationship("Proposal", back_populates="freelancer")

class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, index=True)
    description = Column(Text)
    budget = Column(Float)
    status = Column(String, default="open")
    closing_file = Column(String, nullable=True)
    owner_id = Column(Integer, ForeignKey("users.id"))
    owner = relationship("User", back_populates="projects_owned")
    proposals = relationship("Proposal", back_populates="project")

class Proposal(Base):
    __tablename__ = "proposals"
    id = Column(Integer, primary_key=True, index=True)
    price_quote = Column(Float)
    message = Column(Text)
    is_accepted = Column(Boolean, default=False)
    
    project_id = Column(Integer, ForeignKey("projects.id"))
    freelancer_id = Column(Integer, ForeignKey("users.id"))
    
    project = relationship("Project", back_populates="proposals")
    freelancer = relationship("User", back_populates="proposals")

# 乙方(接案人)評價表
class FreelancerRating(Base):
    __tablename__ = "freelancer_ratings"
    id = Column(Integer, primary_key=True, index=True)
    freelancer_id = Column(Integer, ForeignKey("users.id"))  # 被評價的接案人
    rated_by_id = Column(Integer, ForeignKey("users.id"))    # 評價者(委託人)
    project_id = Column(Integer, ForeignKey("projects.id"))  # 所屬專案
    
    # 乙方受評維度: 產出品質、執行效率、合作態度
    quality_rating = Column(Integer)  # 1-5
    efficiency_rating = Column(Integer)  # 1-5
    attitude_rating = Column(Integer)  # 1-5
    
    comment = Column(Text)  # 質性評論
    created_at = Column(String, default=lambda: datetime.utcnow().isoformat())

# 甲方(委託人)評價表
class ClientRating(Base):
    __tablename__ = "client_ratings"
    id = Column(Integer, primary_key=True, index=True)
    client_id = Column(Integer, ForeignKey("users.id"))  # 被評價的委託人
    rated_by_id = Column(Integer, ForeignKey("users.id"))  # 評價者(接案人)
    project_id = Column(Integer, ForeignKey("projects.id"))  # 所屬專案
    
    # 甲方受評維度: 需求合理性、驗收難度、合作態度
    requirement_clarity_rating = Column(Integer)  # 1-5
    acceptance_difficulty_rating = Column(Integer)  # 1-5
    attitude_rating = Column(Integer)  # 1-5
    
    comment = Column(Text)  # 質性評論
    created_at = Column(String, default=lambda: datetime.utcnow().isoformat())

Base.metadata.create_all(bind=engine)

# Pydantic Schemas (驗證模型)
class UserCreate(BaseModel):
    username: str
    email: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class ProjectCreate(BaseModel):
    title: str
    description: str
    budget: float

class ProposalCreate(BaseModel):
    price_quote: float
    message: str

class FreelancerRatingCreate(BaseModel):
    quality_rating: int  # 1-5
    efficiency_rating: int  # 1-5
    attitude_rating: int  # 1-5
    comment: str

class ClientRatingCreate(BaseModel):
    requirement_clarity_rating: int  # 1-5
    acceptance_difficulty_rating: int  # 1-5
    attitude_rating: int  # 1-5
    comment: str

class RatingResponse(BaseModel):
    quality_rating: Optional[int] = None
    efficiency_rating: Optional[int] = None
    requirement_clarity_rating: Optional[int] = None
    acceptance_difficulty_rating: Optional[int] = None
    attitude_rating: float
    comment: str
    created_at: str

# 輔助函式(加密與 Token)

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 取得當前登入的使用者
def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise credentials_exception
    return user

# API 路由

app = FastAPI(title="工作委託平台API")

# 只要網址是/static 開頭的，就去static資料夾找檔案
app.mount("/static", StaticFiles(directory="static", html=True), name="static")

# 讓瀏覽器可以下載uploads資料夾內的檔案
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

@app.get("/")
def read_root():
    return {"message": "歡迎來到工作委託平台 API"}

# [註冊]
@app.post("/users/", tags=["Auth"])
def create_user(user: UserCreate, db: Session = Depends(get_db)):
    # 檢查帳號是否已存在
    db_user = db.query(User).filter(User.username == user.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Username already registered")
    
    # 加密密碼並存入
    hashed_password = get_password_hash(user.password)
    new_user = User(username=user.username, email=user.email, hashed_password=hashed_password)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return {"username": new_user.username, "email": new_user.email}

# [登入]取得 Token
@app.post("/token", response_model=Token, tags=["Auth"])
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

# [測試]查看此帳號是誰 (需要登入)
@app.get("/users/me/", tags=["Auth"])
def read_users_me(current_user: User = Depends(get_current_user)):
    return current_user

# [專案]發布專案 (需要登入，自動帶入 owner_id)
@app.post("/projects/", tags=["Projects"])
def create_project(project: ProjectCreate, 
                   db: Session = Depends(get_db), 
                   current_user: User = Depends(get_current_user)): # 加入這行來驗證身分
    
    # 使用 current_user.id 自動填入 owner_id
    db_project = Project(**project.model_dump(), owner_id=current_user.id)
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    return db_project

# [專案]查詢所有專案
@app.get("/projects/", tags=["Projects"])
def read_projects(
    status: Optional[str] = None, # 🔥 新增這個參數 (記得確認上方有 import Optional)
    skip: int = 0, 
    limit: int = 10, 
    db: Session = Depends(get_db)
):
    query = db.query(Project)
    
    # 🔥 如果有傳入 status (例如 ?status=open)，就只查那個狀態
    if status:
        query = query.filter(Project.status == status)
        
    projects = query.offset(skip).limit(limit).all()
    return projects

# Dashboard與互動邏輯

# 查看「我」發布的專案(委託人)
@app.get("/my/projects", tags=["Dashboard"])
def read_my_projects(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(Project).filter(Project.owner_id == current_user.id).all()

# 查看我提出的提案(接案人)
@app.get("/my/proposals", tags=["Dashboard"])
def read_my_proposals(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # 使用 Join 連線查詢，一次抓出 Proposal 和對應的 Project
    proposals = db.query(Proposal).join(Project).filter(Proposal.freelancer_id == current_user.id).all()
    
    # 我們手動組裝回傳的資料，加入專案目前的狀態
    results = []
    for p in proposals:
        results.append({
            "id": p.id,
            "project_id": p.project_id,
            "price_quote": p.price_quote,
            "message": p.message,
            "is_accepted": p.is_accepted,
            # 給前端判斷用
            "project_title": p.project.title,
            "project_status": p.project.status 
        })
    return results

# [互動]對特定專案提出報價(接案人)
@app.post("/projects/{project_id}/proposals/", tags=["Interaction"])
def create_proposal(
    project_id: int, 
    proposal: ProposalCreate, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    # 檢查專案是否存在
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # 不能投給自己的專案
    if project.owner_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot propose to your own project")

    # 新增這段檢查邏輯(BUG修復 1)
    existing_proposal = db.query(Proposal).filter(
        Proposal.project_id == project_id,
        Proposal.freelancer_id == current_user.id
    ).first()
    
    if existing_proposal:
        raise HTTPException(status_code=400, detail="You have already submitted a proposal for this project.")
    # -------------------------------------

    # 建立提案
    db_proposal = Proposal(
        **proposal.model_dump(),
        project_id=project_id,
        freelancer_id=current_user.id
    )
    db.add(db_proposal)
    db.commit()
    db.refresh(db_proposal)
    return db_proposal

# [互動]接受提案(委託人)
@app.put("/proposals/{proposal_id}/accept", tags=["Interaction"])
def accept_proposal(
    proposal_id: int, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    # 1. 找提案
    proposal = db.query(Proposal).filter(Proposal.id == proposal_id).first()
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")
    
    # 找專案，並確認目前操作者是該專案的擁有者
    project = db.query(Project).filter(Project.id == proposal.project_id).first()
    if project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to accept proposals for this project")
    
    # 更新狀態
    proposal.is_accepted = True
    project.status = "in_progress" # 將專案狀態改為進行中
    
    db.commit()
    return {"message": "Proposal accepted", "project_status": "in_progress"}

# [查詢]查看某個專案的所有提案 (通常是委託人要看誰來應徵)
@app.get("/projects/{project_id}/proposals", tags=["Interaction"])
def read_project_proposals(
    project_id: int, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    # 這裡可以加邏輯：只有專案擁有者才能看到報價細節 (視需求而定)
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
         raise HTTPException(status_code=404, detail="Project not found")
         
    return db.query(Proposal).filter(Proposal.project_id == project_id).all()

# --- 新增功能：結案與檔案上傳 ---

# [接案人]上傳結案檔案 (提交驗收)
@app.post("/projects/{project_id}/submit", tags=["Closing"])
async def submit_project(
    project_id: int, 
    file: UploadFile = File(...), 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    # 檢查專案與權限
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # 確認目前使用者是否為該專案的「得標者」 (這裡簡化邏輯：只要有被接受的提案就算)
    accepted_proposal = db.query(Proposal).filter(
        Proposal.project_id == project_id, 
        Proposal.is_accepted == True,
        Proposal.freelancer_id == current_user.id
    ).first()

    if not accepted_proposal:
         raise HTTPException(status_code=403, detail="You are not the active freelancer for this project")

    # 儲存檔案
    upload_dir = "uploads"
    if not os.path.exists(upload_dir):
        os.makedirs(upload_dir)
    
    # 檔名格式：project_{id}_{原本檔名}
    file_location = f"{upload_dir}/project_{project_id}_{file.filename}"
    
    with open(file_location, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # 更新資料庫
    project.closing_file = file_location
    project.status = "reviewing" # 狀態改為「待審核」
    db.commit()
    
    return {"filename": file.filename, "status": "Project submitted for review"}

# 委託人審核結案(接受或退回)
@app.post("/projects/{project_id}/review", tags=["Closing"])
def review_project(
    project_id: int, 
    decision: str, # accept 或 reject
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    if project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    if project.status != "reviewing":
        raise HTTPException(status_code=400, detail="Project is not under review")

    if decision == "accept":
        project.status = "completed"
        msg = "Project completed successfully!"
    elif decision == "reject":
        project.status = "in_progress" # 退回進行中
        project.closing_file = None    # 清除舊檔案記錄 (可選)
        msg = "Project rejected, sent back for revision."
    else:
        raise HTTPException(status_code=400, detail="Invalid decision. Use 'accept' or 'reject'")
    
    db.commit()
    return {"message": msg, "project_status": project.status}

# --- 評價系統 (Rating System) ---

# [評價]委託人評價接案人
@app.post("/projects/{project_id}/rate-freelancer", tags=["Rating"])
def rate_freelancer(
    project_id: int,
    rating: FreelancerRatingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """委託人(甲方) 對接案人(乙方)評價"""
    # 檢查專案存在
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # 確認目前使用者是該專案的委託人
    if project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only project owner can rate freelancer")
    
    # 專案必須已完成
    if project.status != "completed":
        raise HTTPException(status_code=400, detail="Project must be completed before rating")
    
    # 確認接案人存在
    accepted_proposal = db.query(Proposal).filter(
        Proposal.project_id == project_id,
        Proposal.is_accepted == True
    ).first()
    if not accepted_proposal:
        raise HTTPException(status_code=400, detail="No accepted proposal for this project")
    
    freelancer_id = accepted_proposal.freelancer_id
    
    # 檢查是否已經評價過
    existing_rating = db.query(FreelancerRating).filter(
        FreelancerRating.freelancer_id == freelancer_id,
        FreelancerRating.rated_by_id == current_user.id,
        FreelancerRating.project_id == project_id
    ).first()
    
    if existing_rating:
        raise HTTPException(status_code=400, detail="You have already rated this freelancer for this project")
    
    # 驗證評分範圍
    if not (1 <= rating.quality_rating <= 5 and 1 <= rating.efficiency_rating <= 5 and 1 <= rating.attitude_rating <= 5):
        raise HTTPException(status_code=400, detail="Ratings must be between 1 and 5")
    
    # 新增評價
    db_rating = FreelancerRating(
        freelancer_id=freelancer_id,
        rated_by_id=current_user.id,
        project_id=project_id,
        quality_rating=rating.quality_rating,
        efficiency_rating=rating.efficiency_rating,
        attitude_rating=rating.attitude_rating,
        comment=rating.comment
    )
    db.add(db_rating)
    db.commit()
    db.refresh(db_rating)
    return {"message": "Rating submitted successfully"}

# [評價]接案人評價委託人
@app.post("/projects/{project_id}/rate-client", tags=["Rating"])
def rate_client(
    project_id: int,
    rating: ClientRatingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """接案人(乙方) 對委託人(甲方)評價"""
    # 檢查專案存在
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # 確認目前使用者是該專案的接案人
    accepted_proposal = db.query(Proposal).filter(
        Proposal.project_id == project_id,
        Proposal.is_accepted == True,
        Proposal.freelancer_id == current_user.id
    ).first()
    
    if not accepted_proposal:
        raise HTTPException(status_code=403, detail="Only accepted freelancer can rate client")
    
    # 專案必須已完成
    if project.status != "completed":
        raise HTTPException(status_code=400, detail="Project must be completed before rating")
    
    # 檢查是否已經評價過
    existing_rating = db.query(ClientRating).filter(
        ClientRating.client_id == project.owner_id,
        ClientRating.rated_by_id == current_user.id,
        ClientRating.project_id == project_id
    ).first()
    
    if existing_rating:
        raise HTTPException(status_code=400, detail="You have already rated this client for this project")
    
    # 驗證評分範圍
    if not (1 <= rating.requirement_clarity_rating <= 5 and 1 <= rating.acceptance_difficulty_rating <= 5 and 1 <= rating.attitude_rating <= 5):
        raise HTTPException(status_code=400, detail="Ratings must be between 1 and 5")
    
    # 新增評價
    db_rating = ClientRating(
        client_id=project.owner_id,
        rated_by_id=current_user.id,
        project_id=project_id,
        requirement_clarity_rating=rating.requirement_clarity_rating,
        acceptance_difficulty_rating=rating.acceptance_difficulty_rating,
        attitude_rating=rating.attitude_rating,
        comment=rating.comment
    )
    db.add(db_rating)
    db.commit()
    db.refresh(db_rating)
    return {"message": "Rating submitted successfully"}

# [查詢]查看接案人的平均評價
@app.get("/freelancers/{freelancer_id}/rating", tags=["Rating"])
def get_freelancer_rating(
    freelancer_id: int,
    db: Session = Depends(get_db)
):
    """查詢接案人的平均評分與評論"""
    # 檢查接案人存在
    freelancer = db.query(User).filter(User.id == freelancer_id).first()
    if not freelancer:
        raise HTTPException(status_code=404, detail="Freelancer not found")
    
    # 獲取該接案人的所有評價
    ratings = db.query(FreelancerRating).filter(FreelancerRating.freelancer_id == freelancer_id).all()
    
    if not ratings:
        return {
            "freelancer_id": freelancer_id,
            "username": freelancer.username,
            "total_ratings": 0,
            "average_quality": 0,
            "average_efficiency": 0,
            "average_attitude": 0,
            "average_overall": 0,
            "comments": []
        }
    
    # 計算平均值
    total_quality = sum(r.quality_rating for r in ratings)
    total_efficiency = sum(r.efficiency_rating for r in ratings)
    total_attitude = sum(r.attitude_rating for r in ratings)
    count = len(ratings)
    
    avg_quality = round(total_quality / count, 2)
    avg_efficiency = round(total_efficiency / count, 2)
    avg_attitude = round(total_attitude / count, 2)
    avg_overall = round((total_quality + total_efficiency + total_attitude) / (count * 3), 2)
    
    # 提取評論
    comments = [{"comment": r.comment, "created_at": r.created_at} for r in ratings if r.comment]
    
    return {
        "freelancer_id": freelancer_id,
        "username": freelancer.username,
        "total_ratings": count,
        "average_quality": avg_quality,
        "average_efficiency": avg_efficiency,
        "average_attitude": avg_attitude,
        "average_overall": avg_overall,
        "comments": comments
    }

# [查詢]查看委託人的平均評價
@app.get("/clients/{client_id}/rating", tags=["Rating"])
def get_client_rating(
    client_id: int,
    db: Session = Depends(get_db)
):
    """查詢委託人的平均評分與評論"""
    # 檢查委託人存在
    client = db.query(User).filter(User.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    
    # 獲取該委託人的所有評價
    ratings = db.query(ClientRating).filter(ClientRating.client_id == client_id).all()
    
    if not ratings:
        return {
            "client_id": client_id,
            "username": client.username,
            "total_ratings": 0,
            "average_requirement_clarity": 0,
            "average_acceptance_difficulty": 0,
            "average_attitude": 0,
            "average_overall": 0,
            "comments": []
        }
    
    # 計算平均值
    total_clarity = sum(r.requirement_clarity_rating for r in ratings)
    total_difficulty = sum(r.acceptance_difficulty_rating for r in ratings)
    total_attitude = sum(r.attitude_rating for r in ratings)
    count = len(ratings)
    
    avg_clarity = round(total_clarity / count, 2)
    avg_difficulty = round(total_difficulty / count, 2)
    avg_attitude = round(total_attitude / count, 2)
    avg_overall = round((total_clarity + total_difficulty + total_attitude) / (count * 3), 2)
    
    # 提取評論
    comments = [{"comment": r.comment, "created_at": r.created_at} for r in ratings if r.comment]
    
    return {
        "client_id": client_id,
        "username": client.username,
        "total_ratings": count,
        "average_requirement_clarity": avg_clarity,
        "average_acceptance_difficulty": avg_difficulty,
        "average_attitude": avg_attitude,
        "average_overall": avg_overall,
        "comments": comments
    }

# [檢查]檢查當前用戶是否已評價特定接案人
@app.get("/projects/{project_id}/check-freelancer-rating", tags=["Rating"])
def check_freelancer_rating(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """檢查當前用戶(委託人)是否已評價該專案的接案人"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    accepted_proposal = db.query(Proposal).filter(
        Proposal.project_id == project_id,
        Proposal.is_accepted == True
    ).first()
    
    if not accepted_proposal:
        return {"has_rated": False}
    
    existing_rating = db.query(FreelancerRating).filter(
        FreelancerRating.freelancer_id == accepted_proposal.freelancer_id,
        FreelancerRating.rated_by_id == current_user.id,
        FreelancerRating.project_id == project_id
    ).first()
    
    return {"has_rated": existing_rating is not None}

# [檢查]檢查當前用戶是否已評價特定委託人
@app.get("/projects/{project_id}/check-client-rating", tags=["Rating"])
def check_client_rating(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """檢查當前用戶(接案人)是否已評價該專案的委託人"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    existing_rating = db.query(ClientRating).filter(
        ClientRating.client_id == project.owner_id,
        ClientRating.rated_by_id == current_user.id,
        ClientRating.project_id == project_id
    ).first()
    
    return {"has_rated": existing_rating is not None}