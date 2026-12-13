"""Mobile face check-in API and static UI."""
import asyncio
import hashlib
import json
import os
import secrets
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2
import numpy as np
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DATA = ROOT / "data"
PHOTOS = DATA / "photos"
STATIC = ROOT / "app" / "static"
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/checkin.db")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
SESSION_SECRET = os.getenv("SESSION_SECRET", "")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
ALLOW_PUBLIC_REGISTRATION = os.getenv("ALLOW_PUBLIC_REGISTRATION", "true").lower() == "true"
TIMEZONE = ZoneInfo(os.getenv("TIMEZONE", "Asia/Shanghai"))
MATCH_THRESHOLD = float(os.getenv("MATCH_THRESHOLD", "0.40"))
FACE_DETECTION_SCORE_THRESHOLD = float(os.getenv("FACE_DETECTION_SCORE_THRESHOLD", "0.60"))
PUBLIC_REQUESTS_PER_MINUTE = int(os.getenv("PUBLIC_REQUESTS_PER_MINUTE", "20"))
INFERENCE_WAIT_SECONDS = float(os.getenv("INFERENCE_WAIT_SECONDS", "3"))
MAX_IMAGE_BYTES = 8 * 1024 * 1024

DATA.mkdir(exist_ok=True)
PHOTOS.mkdir(exist_ok=True)
engine_kwargs = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}
engine = create_engine(DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Admin(Base):
    __tablename__ = "admins"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))


class Person(Base):
    __tablename__ = "people"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_no: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    department: Mapped[str] = mapped_column(String(120), default="")
    embedding: Mapped[str] = mapped_column(Text)
    photo_name: Mapped[str] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (UniqueConstraint("person_id", "day", name="uq_person_day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id"), index=True)
    day: Mapped[date] = mapped_column(Date)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Attempt(Base):
    __tablename__ = "attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[str | None] = mapped_column(ForeignKey("people.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(24))
    similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class RegistryState(Base):
    __tablename__ = "registry_state"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(Integer, default=1)


def get_db():
    with SessionLocal() as db:
        yield db


def password_hash(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 260000)
    return f"{salt}${digest.hex()}"


def password_valid(password: str, encoded: str) -> bool:
    try:
        salt, _ = encoded.split("$", 1)
        return secrets.compare_digest(password_hash(password, salt), encoded)
    except (ValueError, TypeError):
        return False


def iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def require_admin(request: Request) -> str:
    username = request.session.get("admin")
    if not username:
        raise HTTPException(401, "请先登录管理员账号")
    return username


def require_admin_write(request: Request, username: str = Depends(require_admin)) -> str:
    if request.headers.get("X-Requested-With") != "FaceCheckin":
        raise HTTPException(403, "缺少请求标记")
    return username


class WindowLimiter:
    def __init__(self):
        self.lock = threading.Lock()
        self.calls: dict[str, list[float]] = {}

    def check(self, request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with self.lock:
            previous = [t for t in self.calls.get(ip, []) if now - t < 60]
            if len(previous) >= PUBLIC_REQUESTS_PER_MINUTE:
                raise HTTPException(429, "操作太频繁，请一分钟后重试")
            previous.append(now)
            self.calls[ip] = previous
            if len(self.calls) > 10000:
                self.calls = {key: times for key, times in self.calls.items() if now - times[-1] < 60}


limiter = WindowLimiter()


class FaceEngine:
    def __init__(self):
        detector_path = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
        recognizer_path = ROOT / "models" / "face_recognition_sface_2021dec.onnx"
        if not detector_path.exists() or not recognizer_path.exists():
            raise RuntimeError("缺少 ONNX 模型，请先执行 python download_models.py")
        cv2.setNumThreads(1)
        # Lower the score threshold for softer phone photos; keep it configurable.
        self.detector = cv2.FaceDetectorYN.create(str(detector_path), "", (320, 320), FACE_DETECTION_SCORE_THRESHOLD, 0.3, 5000)
        self.recognizer = cv2.FaceRecognizerSF.create(str(recognizer_path), "")

    def extract(self, raw: bytes) -> tuple[np.ndarray, bytes]:
        image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("不是有效的图片，请重新拍照")
        height, width = image.shape[:2]
        if min(height, width) < 160:
            raise ValueError("照片分辨率太低")
        scale = min(1.0, 1600 / max(height, width))
        if scale < 1:
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        self.detector.setInputSize((image.shape[1], image.shape[0]))
        _, faces = self.detector.detect(image)
        if faces is None or len(faces) == 0:
            # Some camera/gallery uploads lose EXIF orientation. Only retry
            # rotations when the original orientation has no detected face.
            for rotation in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE, cv2.ROTATE_180):
                rotated = cv2.rotate(image, rotation)
                self.detector.setInputSize((rotated.shape[1], rotated.shape[0]))
                _, faces = self.detector.detect(rotated)
                if faces is not None and len(faces) > 0:
                    image = rotated
                    break
        if faces is None or len(faces) == 0:
            raise ValueError("未检测到人脸：请检查照片预览是否清晰、只有一人且脸部占画面较大部分；尽量使用 JPG 或 PNG")
        if len(faces) != 1:
            raise ValueError("照片中只能有一张人脸")
        face = faces[0]
        if min(face[2], face[3]) < 55:
            raise ValueError("人脸太小，请靠近镜头")
        aligned = self.recognizer.alignCrop(image, face)
        feature = self.recognizer.feature(aligned).reshape(-1).astype(np.float32)
        norm = float(np.linalg.norm(feature))
        if not np.isfinite(norm) or norm < 1e-8:
            raise ValueError("照片质量不足，无法提取人脸特征")
        feature /= norm
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            raise ValueError("图片处理失败")
        return feature, encoded.tobytes()


class FaceIndex:
    def __init__(self):
        self.lock = threading.Lock()
        self.version = -1
        self.ids: list[str] = []
        self.matrix = np.empty((0, 128), dtype=np.float32)

    def get(self, db: Session) -> tuple[list[str], np.ndarray]:
        state = db.get(RegistryState, 1)
        version = state.version if state else 0
        with self.lock:
            if version != self.version:
                rows = db.scalars(select(Person).where(Person.active.is_(True))).all()
                self.ids = [person.id for person in rows]
                vectors = [np.asarray(json.loads(person.embedding), dtype=np.float32) for person in rows]
                self.matrix = np.stack(vectors) if vectors else np.empty((0, 128), dtype=np.float32)
                self.version = version
            return self.ids, self.matrix


index = FaceIndex()
face_engine: FaceEngine | None = None
inference_slot = asyncio.Semaphore(1)


def bump_registry(db: Session) -> None:
    result = db.execute(update(RegistryState).where(RegistryState.id == 1).values(version=RegistryState.version + 1))
    if result.rowcount != 1:
        raise RuntimeError("Registry state missing")


async def read_photo(photo: UploadFile) -> bytes:
    raw = await photo.read(MAX_IMAGE_BYTES + 1)
    await photo.close()
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "照片不能超过 8 MB")
    if not raw:
        raise HTTPException(400, "请上传照片")
    return raw


async def extract_face(raw: bytes) -> tuple[np.ndarray, bytes]:
    global face_engine
    if face_engine is None:
        raise HTTPException(503, "人脸模型尚未加载")
    try:
        await asyncio.wait_for(inference_slot.acquire(), timeout=INFERENCE_WAIT_SECONDS)
    except asyncio.TimeoutError:
        raise HTTPException(503, "当前签到较多，请稍后重试", headers={"Retry-After": "3"})
    try:
        try:
            return await run_in_threadpool(face_engine.extract, raw)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    finally:
        inference_slot.release()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global face_engine
    if len(SESSION_SECRET) < 32 or len(ADMIN_PASSWORD) < 8:
        raise RuntimeError("请在 .env 设置至少 32 字符的 SESSION_SECRET 和至少 8 字符的 ADMIN_PASSWORD")
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.get(RegistryState, 1) is None:
            db.add(RegistryState(id=1, version=1))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
        if db.scalar(select(Admin).where(Admin.username == ADMIN_USERNAME)) is None:
            db.add(Admin(username=ADMIN_USERNAME, password_hash=password_hash(ADMIN_PASSWORD)))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
    face_engine = FaceEngine()
    yield
    face_engine = None


app = FastAPI(title="人脸签到系统", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET or "not-configured", https_only=COOKIE_SECURE, same_site="lax")
app.mount("/assets", StaticFiles(directory=STATIC), name="assets")


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"ok": face_engine is not None, "model": "YuNet + SFace"}


@app.get("/api/config")
def config():
    return {"public_registration": ALLOW_PUBLIC_REGISTRATION}


class LoginBody(BaseModel):
    username: str
    password: str


@app.post("/api/login")
def login(body: LoginBody, request: Request, db: Session = Depends(get_db)):
    admin = db.scalar(select(Admin).where(Admin.username == body.username))
    if admin is None or not password_valid(body.password, admin.password_hash):
        raise HTTPException(401, "账号或密码错误")
    request.session.clear()
    request.session["admin"] = admin.username
    return {"username": admin.username}


@app.post("/api/logout")
def logout(request: Request, _username: str = Depends(require_admin_write)):
    request.session.clear()
    return {"ok": True}


@app.get("/api/me")
def me(username: str = Depends(require_admin)):
    return {"username": username}


async def register_person(name: str, student_no: str, department: str, photo: UploadFile, db: Session):
    name, student_no, department = name.strip(), student_no.strip(), department.strip()
    if not 1 <= len(name) <= 80 or not 1 <= len(student_no) <= 40 or len(department) > 120:
        raise HTTPException(422, "姓名、学号或院系长度不符合要求")
    if db.scalar(select(Person.id).where(Person.student_no == student_no)):
        raise HTTPException(409, "这个学号已经注册")
    feature, normalized_photo = await extract_face(await read_photo(photo))
    identifier = str(uuid.uuid4())
    filename = f"{identifier}.jpg"
    target = PHOTOS / filename
    await run_in_threadpool(target.write_bytes, normalized_photo)
    db.add(Person(id=identifier, name=name, student_no=student_no, department=department,
                  embedding=json.dumps(feature.tolist()), photo_name=filename))
    bump_registry(db)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        target.unlink(missing_ok=True)
        raise HTTPException(409, "这个学号已经注册") from exc
    return {"id": identifier, "name": name, "student_no": student_no, "message": "注册成功"}


@app.post("/api/register", status_code=201)
async def public_register(request: Request, name: str = Form(...), student_no: str = Form(...),
                          department: str = Form(""), photo: UploadFile = File(...), db: Session = Depends(get_db)):
    if not ALLOW_PUBLIC_REGISTRATION:
        raise HTTPException(403, "公开注册已关闭，请联系管理员")
    limiter.check(request)
    return await register_person(name, student_no, department, photo, db)


@app.post("/api/admin/people", status_code=201)
async def admin_register(name: str = Form(...), student_no: str = Form(...), department: str = Form(""),
                         photo: UploadFile = File(...), db: Session = Depends(get_db),
                         _username: str = Depends(require_admin_write)):
    return await register_person(name, student_no, department, photo, db)


def add_attempt(db: Session, status: str, person_id: str | None, score: float | None) -> None:
    db.add(Attempt(status=status, person_id=person_id, similarity=score))
    db.commit()


@app.post("/api/checkin")
async def checkin(request: Request, photo: UploadFile = File(...), db: Session = Depends(get_db)):
    limiter.check(request)
    feature, _ = await extract_face(await read_photo(photo))
    ids, matrix = index.get(db)
    if not ids:
        add_attempt(db, "unknown", None, None)
        return {"status": "unknown", "message": "未找到已录入人员，请先注册或联系管理员"}
    scores = matrix @ feature
    best = int(np.argmax(scores))
    score = float(scores[best])
    if score < MATCH_THRESHOLD:
        add_attempt(db, "unknown", None, score)
        return {"status": "unknown", "message": "未识别到已录入人员，请重新拍照或联系管理员"}
    person = db.get(Person, ids[best])
    if person is None or not person.active:
        add_attempt(db, "unknown", None, score)
        return {"status": "unknown", "message": "未识别到已录入人员"}
    today = datetime.now(TIMEZONE).date()
    existing = db.scalar(select(Attendance).where(Attendance.person_id == person.id, Attendance.day == today))
    if existing is not None:
        add_attempt(db, "duplicate", person.id, score)
        return {"status": "duplicate", "message": f"{person.name} 今天已经签到", "name": person.name, "student_no": person.student_no}
    db.add(Attendance(person_id=person.id, day=today))
    try:
        db.commit()
        status = "accepted"
    except IntegrityError:
        db.rollback()
        status = "duplicate"
    add_attempt(db, status, person.id, score)
    return {"status": status, "message": f"{person.name} 签到成功" if status == "accepted" else f"{person.name} 今天已经签到",
            "name": person.name, "student_no": person.student_no}


@app.get("/api/admin/people")
def list_people(db: Session = Depends(get_db), _username: str = Depends(require_admin)):
    rows = db.scalars(select(Person).order_by(Person.created_at.desc())).all()
    return [{"id": p.id, "student_no": p.student_no, "name": p.name, "department": p.department,
             "active": p.active, "created_at": iso(p.created_at), "photo_url": f"/api/admin/people/{p.id}/photo?v={p.photo_name}"} for p in rows]


@app.get("/api/admin/people/{person_id}/photo")
def person_photo(person_id: str, db: Session = Depends(get_db), _username: str = Depends(require_admin)):
    person = db.get(Person, person_id)
    if person is None:
        raise HTTPException(404, "人员不存在")
    return FileResponse(PHOTOS / person.photo_name, media_type="image/jpeg")


@app.post("/api/admin/people/{person_id}/photo")
async def replace_photo(person_id: str, photo: UploadFile = File(...), db: Session = Depends(get_db),
                        _username: str = Depends(require_admin_write)):
    person = db.get(Person, person_id)
    if person is None:
        raise HTTPException(404, "人员不存在")
    feature, normalized_photo = await extract_face(await read_photo(photo))
    old = PHOTOS / person.photo_name
    filename = f"{uuid.uuid4()}.jpg"
    target = PHOTOS / filename
    await run_in_threadpool(target.write_bytes, normalized_photo)
    person.photo_name = filename
    person.embedding = json.dumps(feature.tolist())
    bump_registry(db)
    try:
        db.commit()
    except Exception:
        db.rollback()
        target.unlink(missing_ok=True)
        raise
    old.unlink(missing_ok=True)
    return {"message": "标准照片已更新"}


class ActiveBody(BaseModel):
    active: bool


@app.patch("/api/admin/people/{person_id}/active")
def set_active(person_id: str, body: ActiveBody, db: Session = Depends(get_db),
               _username: str = Depends(require_admin_write)):
    person = db.get(Person, person_id)
    if person is None:
        raise HTTPException(404, "人员不存在")
    person.active = body.active
    bump_registry(db)
    db.commit()
    return {"active": person.active}


@app.get("/api/admin/records")
def records(db: Session = Depends(get_db), _username: str = Depends(require_admin)):
    rows = db.scalars(select(Attempt).order_by(Attempt.created_at.desc()).limit(200)).all()
    people = {p.id: p for p in db.scalars(select(Person)).all()}
    return [{"id": a.id, "status": a.status, "name": people[a.person_id].name if a.person_id in people else "未识别",
             "student_no": people[a.person_id].student_no if a.person_id in people else "—",
             "similarity": round(a.similarity, 3) if a.similarity is not None else None,
             "created_at": iso(a.created_at)} for a in rows]


@app.get("/api/admin/stats")
def stats(db: Session = Depends(get_db), _username: str = Depends(require_admin)):
    today = datetime.now(TIMEZONE).date()
    return {
        "people": db.scalar(select(func.count()).select_from(Person).where(Person.active.is_(True))),
        "today": db.scalar(select(func.count()).select_from(Attendance).where(Attendance.day == today)),
        "unknown": db.scalar(select(func.count()).select_from(Attempt).where(Attempt.status == "unknown")),
    }
