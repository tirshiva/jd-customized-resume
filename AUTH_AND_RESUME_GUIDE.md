# User Authentication & Resume Management - Implementation Guide

## What's New

### Backend Features Implemented ✅

#### 1. **User Authentication (JWT)**
- User registration with email validation
- Secure login with password hashing (PBKDF2)
- JWT tokens (access + refresh)
- Protected endpoints with `@Depends(get_current_user)`

**API Endpoints:**
```
POST   /api/v1/auth/register      # Register new user
POST   /api/v1/auth/login         # Login user
GET    /api/v1/auth/me            # Get current user profile (protected)
```

#### 2. **Resume Management**
- Upload/manage multiple resumes per user
- Set default resume for quick access
- File upload support (txt, pdf, docx)
- Organized by user account

**API Endpoints:**
```
POST   /api/v1/resumes            # Upload resume (text)
POST   /api/v1/resumes/upload     # Upload resume (file)
GET    /api/v1/resumes            # List user's resumes (protected)
GET    /api/v1/resumes/{id}       # Get resume details (protected)
DELETE /api/v1/resumes/{id}       # Delete resume (protected)
POST   /api/v1/resumes/{id}/set-default  # Set as default (protected)
```

#### 3. **Semantic Relevance Scoring**
- Calculate similarity between resume and job description
- Returns score 0-1 (0 = no match, 1 = perfect match)
- Section-by-section scoring (skills, experience, education)
- Fallback to keyword matching if embedding fails

**Usage:**
```python
from app.services.semantic_similarity import SemanticSimilarityService

similarity = SemanticSimilarityService(embedding_service)
score = await similarity.calculate_similarity(resume_text, job_description)
# Returns: 0.75 (75% relevant)
```

---

## API Documentation

### Authentication Endpoints

#### Register User
```http
POST /api/v1/auth/register
Content-Type: application/json

{
  "username": "john_doe",
  "email": "john@example.com",
  "password": "SecurePassword123",
  "full_name": "John Doe"
}
```

**Response (201):**
```json
{
  "access_token": "eyJhbGc...",
  "refresh_token": "eyJhbGc...",
  "token_type": "bearer",
  "user_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "username": "john_doe",
  "email": "john@example.com",
  "full_name": "John Doe"
}
```

#### Login User
```http
POST /api/v1/auth/login
Content-Type: application/json

{
  "email": "john@example.com",
  "password": "SecurePassword123"
}
```

**Response (200):** Same as register

#### Get Current User
```http
GET /api/v1/auth/me
Authorization: Bearer {access_token}
```

**Response (200):**
```json
{
  "id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "username": "john_doe",
  "email": "john@example.com",
  "full_name": "John Doe",
  "created_at": "2026-08-08T10:30:00",
  "updated_at": "2026-08-08T10:30:00"
}
```

### Resume Endpoints

#### Upload Resume (Text)
```http
POST /api/v1/resumes
Authorization: Bearer {access_token}
Content-Type: application/json

{
  "name": "Senior Engineer Resume",
  "content": "John Doe\nSenior Software Engineer...\n- 10 years experience\n- Python, Go, Kubernetes"
}
```

#### Upload Resume (File)
```http
POST /api/v1/resumes/upload
Authorization: Bearer {access_token}
Content-Type: multipart/form-data

name: "My Resume"
file: <binary file content>
```

#### List User Resumes
```http
GET /api/v1/resumes
Authorization: Bearer {access_token}
```

**Response (200):**
```json
[
  {
    "id": "a1b2c3d4...",
    "user_id": "f47ac10b...",
    "name": "Senior Engineer Resume",
    "file_name": null,
    "is_default": true,
    "created_at": "2026-08-08T10:30:00",
    "updated_at": "2026-08-08T10:30:00"
  }
]
```

#### Get Resume Details
```http
GET /api/v1/resumes/a1b2c3d4-...
Authorization: Bearer {access_token}
```

**Response (200):**
```json
{
  "id": "a1b2c3d4...",
  "user_id": "f47ac10b...",
  "name": "Senior Engineer Resume",
  "file_name": null,
  "is_default": true,
  "raw_content": "John Doe\nSenior Software Engineer...",
  "created_at": "2026-08-08T10:30:00",
  "updated_at": "2026-08-08T10:30:00"
}
```

#### Set Default Resume
```http
POST /api/v1/resumes/a1b2c3d4-.../set-default
Authorization: Bearer {access_token}
```

---

## Frontend Implementation (Next Steps)

### 1. Authentication Flow
```typescript
// src/pages/Auth.tsx
- LoginForm component
- RegisterForm component
- Store JWT in localStorage
- Redirect to dashboard on login
```

### 2. Dashboard Page
```typescript
// src/pages/Dashboard.tsx
- Upload resume widget
- List of user's resumes
- Select/set default resume
```

### 3. Customize Page
```typescript
// src/pages/Customize.tsx
- Input box for job description (textarea)
- Dropdown to select resume (or paste alternative)
- Submit button
- Results with:
  - Semantic score (0-100%)
  - Skill gaps visualization
  - LaTeX preview
  - Download PDF button
```

### 4. API Client Updates
```typescript
// src/api/client.ts
- Add auth headers to all requests
- Handle 401 responses (redirect to login)
- New endpoints:
  - /auth/register, /auth/login, /auth/me
  - /resumes/* (CRUD operations)
```

### 5. State Management
```typescript
// src/store/auth.ts or use Context API
- Store user info, access token, refresh token
- Auto-logout on token expiration
- Login/logout methods
```

---

## Database Schema

### New Tables

#### users
```sql
CREATE TABLE users (
  id UUID PRIMARY KEY,
  username VARCHAR(255) UNIQUE NOT NULL,
  email VARCHAR(255) UNIQUE NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  full_name VARCHAR(255),
  created_at TIMESTAMP DEFAULT NOW(),
  updated_at TIMESTAMP DEFAULT NOW()
);
```

#### resumes
```sql
CREATE TABLE resumes (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  name VARCHAR(255) NOT NULL,
  raw_content TEXT NOT NULL,
  file_name VARCHAR(255),
  is_default BOOLEAN DEFAULT FALSE,
  created_at TIMESTAMP DEFAULT NOW(),
  updated_at TIMESTAMP DEFAULT NOW()
);
```

---

## Testing

### Test Registration
```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "email": "test@example.com",
    "password": "TestPass123",
    "full_name": "Test User"
  }'
```

### Test Login
```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "TestPass123"
  }'
```

### Test Protected Endpoint
```bash
curl -X GET http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer {access_token}"
```

### Test Upload Resume
```bash
curl -X POST http://localhost:8000/api/v1/resumes \
  -H "Authorization: Bearer {access_token}" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "My Resume",
    "content": "John Doe\nSenior Engineer..."
  }'
```

---

## Error Responses

### 400 Bad Request
```json
{
  "detail": "Username or email already exists"
}
```

### 401 Unauthorized
```json
{
  "detail": "Invalid authentication token"
}
```

### 404 Not Found
```json
{
  "detail": "Resume not found"
}
```

### 500 Internal Server Error
```json
{
  "detail": "Failed to upload resume"
}
```

---

## Security Considerations

1. **Password Hashing**: PBKDF2-SHA256 with 100k iterations
2. **JWT Secret**: Stored in `JWT_SECRET_KEY` environment variable
3. **Token Expiration**: 24 hours for access token, 30 days for refresh token
4. **Authorization**: All endpoints check user ownership (user_id match)
5. **HTTPS**: Should use HTTPS in production

---

## Files Created/Modified

### Backend (Python)
- `app/models/user.py` - User model
- `app/models/resume.py` - Resume model
- `app/auth/__init__.py` - Auth exports
- `app/auth/jwt.py` - JWT token utilities
- `app/auth/password.py` - Password hashing
- `app/auth/service.py` - Auth service
- `app/auth/dependencies.py` - FastAPI dependencies
- `app/api/v1/auth.py` - Auth endpoints
- `app/api/v1/resumes.py` - Resume endpoints
- `app/schemas/auth.py` - Auth schemas
- `app/schemas/resume.py` - Resume schemas
- `app/services/resume_service.py` - Resume service
- `app/services/semantic_similarity.py` - Scoring service
- `app/schemas/api.py` - Updated with semantic score
- `app/api/v1/router.py` - Updated with new routers

### Frontend (Next - To Be Created)
- `src/pages/Auth.tsx` - Login/Register
- `src/pages/Dashboard.tsx` - Resume management
- `src/pages/Customize.tsx` - Job customization
- `src/store/auth.ts` - Auth state
- `src/api/client.ts` - Updated client

---

## Environment Variables

Add to `.env`:
```env
# Already configured
JWT_SECRET_KEY=your-secret-key-here
```

The app uses existing database connection for storing users and resumes.

---

## Next Steps

1. **Database Migration**: Run migrations to create user and resume tables
   ```bash
   cd backend
   alembic upgrade head
   ```

2. **Frontend Auth UI**: Create login/register forms in React
3. **Resume Upload UI**: Build file upload component
4. **Results Display**: Show semantic score with visualization
5. **Testing**: Test all auth flows end-to-end

