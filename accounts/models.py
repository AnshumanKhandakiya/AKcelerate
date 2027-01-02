from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = 'STUDENT', 'Student'
        COLLEGE = 'COLLEGE', 'College'
        COMPANY = 'COMPANY', 'Company'

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    email_verified_at = models.DateTimeField(blank=True, null=True)


class CollegeProfile(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending approval'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='college_profile',
    )
    name = models.CharField(max_length=200)
    domain = models.CharField(max_length=253, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        self.domain = self.domain.strip().lower().lstrip('@')
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.name} ({self.domain})'


class StudentProfile(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending verification'
        VERIFIED = 'VERIFIED', 'Verified'
        REJECTED = 'REJECTED', 'Rejected'
        RESUBMISSION_REQUIRED = 'RESUBMISSION_REQUIRED', 'Resubmission required'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='student_profile',
    )
    college = models.ForeignKey(
        CollegeProfile,
        on_delete=models.PROTECT,
        related_name='students',
    )
    student_id = models.CharField(max_length=50)
    program = models.CharField(max_length=150)
    year_of_study = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING)
    location = models.CharField(max_length=150, blank=True)
    skills = models.TextField(blank=True)
    qualifications = models.TextField(blank=True)
    experience = models.TextField(blank=True)
    review_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='student_reviews_made',
    )
    reviewed_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('college', 'student_id'),
                name='unique_student_id_per_college',
            ),
        ]

    def __str__(self):
        return f'{self.user.get_full_name() or self.user.username} - {self.college.name}'

    def save(self, *args, **kwargs):
        if self.pk:
            previous = StudentProfile.objects.filter(pk=self.pk).first()
            verification_fields = (
                'student_id',
                'program',
                'year_of_study',
                'location',
                'skills',
                'qualifications',
                'experience',
            )
            fields_to_check = verification_fields
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = set(kwargs['update_fields'])
                fields_to_check = tuple(
                    field for field in verification_fields
                    if field in kwargs['update_fields']
                )
            if previous and previous.status != self.Status.PENDING and any(
                getattr(previous, field) != getattr(self, field)
                for field in fields_to_check
            ):
                self.status = self.Status.RESUBMISSION_REQUIRED
                self.review_reason = 'Profile information changed and requires college review.'
                self.reviewed_by = None
                self.reviewed_at = None
                if kwargs.get('update_fields') is not None:
                    kwargs['update_fields'] |= {
                        'status', 'review_reason', 'reviewed_by', 'reviewed_at', 'updated_at',
                    }
        super().save(*args, **kwargs)


class StudentReview(models.Model):
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='reviews')
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    status = models.CharField(max_length=24, choices=StudentProfile.Status.choices)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)


class CompanyProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='company_profile',
    )
    name = models.CharField(max_length=200)
    website = models.URLField(blank=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Opportunity(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        PUBLISHED = 'PUBLISHED', 'Published'
        CLOSED = 'CLOSED', 'Closed'

    company = models.ForeignKey(CompanyProfile, on_delete=models.CASCADE, related_name='opportunities')
    title = models.CharField(max_length=200)
    description = models.TextField()
    required_skills = models.TextField(blank=True)
    qualifications = models.TextField(blank=True)
    eligibility = models.TextField(blank=True)
    location = models.CharField(max_length=150, blank=True)
    deadline = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-created_at',)

    def __str__(self):
        return self.title


class Application(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = 'SUBMITTED', 'Submitted'
        SHORTLISTED = 'SHORTLISTED', 'Shortlisted'
        REJECTED = 'REJECTED', 'Rejected'
        SELECTED = 'SELECTED', 'Selected'

    opportunity = models.ForeignKey(Opportunity, on_delete=models.CASCADE, related_name='applications')
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='applications')
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SUBMITTED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('opportunity', 'student'), name='unique_student_opportunity_application'),
        ]
        ordering = ('-created_at',)
