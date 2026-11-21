import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.http import require_POST
from django.contrib.auth.tokens import default_token_generator
from smtplib import SMTPException

from .forms import (
    ApplicationStatusForm,
    CollegeRegistrationForm,
    CompanyProfileForm,
    CompanyRegistrationForm,
    OpportunityForm,
    StudentProfileForm,
    StudentRegistrationForm,
)
from .models import (
    Application,
    CollegeProfile,
    CompanyProfile,
    Opportunity,
    StudentProfile,
    StudentReview,
    User,
)


PORTALS = {
    'student': ('Student', 'STUDENT'),
    'college': ('College', 'COLLEGE'),
    'company': ('Company', 'COMPANY'),
}
logger = logging.getLogger(__name__)


def _send_student_verification_email(request, user):
    if settings.EMAIL_BACKEND == 'django.core.mail.backends.console.EmailBackend':
        raise SMTPException(
            'Email delivery is not configured. Configure DJANGO_EMAIL_BACKEND and SMTP settings.'
        )
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    verify_url = request.build_absolute_uri(reverse(
        'verify_email',
        kwargs={'uidb64': uid, 'token': token},
    ))
    sent_count = send_mail(
        'Verify your AKcelerate email',
        f'Confirm your student email by opening this link: {verify_url}',
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )
    if sent_count != 1:
        raise SMTPException('The email backend did not accept the verification message.')


def home(request):
    return render(request, 'home.html')


def get_portal(portal):
    portal = portal.lower()
    if portal not in PORTALS:
        raise Http404('Portal not found')
    return portal, PORTALS[portal]


def portal_entry(request, portal):
    portal, (portal_name, expected_role) = get_portal(portal)
    if request.user.is_authenticated:
        if request.user.is_superuser or request.user.role == expected_role:
            return redirect('portal_dashboard', portal=portal)
        messages.error(request, 'Please sign out before choosing a different portal.')
        return redirect('home')
    return render(request, 'accounts/portal_entry.html', {
        'portal': portal,
        'portal_name': portal_name,
    })


def portal_login(request, portal):
    portal, (portal_name, expected_role) = get_portal(portal)
    if request.user.is_authenticated:
        if request.user.is_superuser or request.user.role == expected_role:
            return redirect('portal_dashboard', portal=portal)
        messages.error(request, 'Please sign out before choosing a different portal.')
        return redirect('home')
    if request.method == 'POST':
        user = authenticate(
            request,
            username=request.POST.get('username', '').strip(),
            password=request.POST.get('password', ''),
        )
        if user is not None and (user.is_superuser or user.role == expected_role):
            login(request, user)
            return redirect('portal_dashboard', portal=portal)
        messages.error(request, f'Those details do not match an active {portal_name} account.')
    return render(request, 'accounts/login.html', {
        'portal': portal,
        'portal_name': portal_name,
    })


def portal_register(request, portal):
    portal, (portal_name, expected_role) = get_portal(portal)
    if request.user.is_authenticated:
        if request.user.is_superuser or request.user.role == expected_role:
            return redirect('portal_dashboard', portal=portal)
        messages.error(request, 'Please sign out before registering for a different portal.')
        return redirect('home')

    form_class = {
        'student': StudentRegistrationForm,
        'college': CollegeRegistrationForm,
        'company': CompanyRegistrationForm,
    }[portal]
    form = form_class(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save(commit=False)
                user.role = expected_role
                if portal == 'student':
                    user.is_active = False
                user.save()
                if portal == 'student':
                    domain = user.email.rsplit('@', 1)[-1].lower()
                    college = CollegeProfile.objects.get(
                        domain=domain,
                        status=CollegeProfile.Status.APPROVED,
                    )
                    StudentProfile.objects.create(
                        user=user,
                        college=college,
                        student_id=form.cleaned_data['student_id'],
                        program=form.cleaned_data['program'],
                    )
                    _send_student_verification_email(request, user)
                elif portal == 'college':
                    domain = user.email.rsplit('@', 1)[-1].lower()
                    CollegeProfile.objects.create(
                        user=user,
                        name=form.cleaned_data['college_name'],
                        domain=domain,
                    )
                else:
                    CompanyProfile.objects.create(
                        user=user,
                        name=form.cleaned_data['company_name'].strip(),
                        website=form.cleaned_data.get('website', ''),
                    )
        except CollegeProfile.DoesNotExist:
            form.add_error('email', 'This college domain is no longer approved. Please contact your college.')
        except IntegrityError:
            form.add_error(None, 'An account or profile with those details already exists.')
        except (OSError, SMTPException):
            if portal != 'student':
                raise
            logger.exception('Could not send student email verification')
            form.add_error(None, 'We could not send the verification email. Please try again later.')
        else:
            if portal == 'student':
                messages.success(request, 'Check your college email for a verification link before signing in.')
            elif portal == 'college':
                messages.success(request, 'Your college registration is awaiting administrator approval.')
            else:
                messages.success(request, 'Your company account is ready. Sign in to continue.')
            return redirect('portal_login', portal=portal)

    note = ''
    if portal == 'student':
        note = 'Use your approved college-issued email. You must verify it before signing in.'
    elif portal == 'college':
        note = 'An administrator must approve your college domain before students can register with it.'
    return render(request, 'accounts/register.html', {
        'portal': portal,
        'portal_name': portal_name,
        'form': form,
        'registration_note': note,
    })


def verify_email(request, uidb64, token):
    user = None
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid, role=User.Role.STUDENT)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        pass
    valid_token = (
        user is not None
        and user.email_verified_at is None
        and StudentProfile.objects.filter(user=user).exists()
        and default_token_generator.check_token(user, token)
    )
    if not valid_token:
        return render(request, 'accounts/email_verification.html', {'valid': False})
    if request.method == 'POST':
        verified_at = timezone.now()
        updated_count = User.objects.filter(
            pk=user.pk,
            email_verified_at__isnull=True,
        ).update(is_active=True, email_verified_at=verified_at)
        if updated_count != 1:
            return render(request, 'accounts/email_verification.html', {'valid': False})
        messages.success(request, 'Your email is verified. You can now sign in; your college must review your profile.')
        return redirect('portal_login', portal='student')
    return render(request, 'accounts/email_verification.html', {'valid': True})


@require_POST
def resend_email_verification(request):
    if not request.user.is_authenticated:
        return redirect('portal_login', portal='student')
    if request.user.is_superuser or request.user.role != User.Role.STUDENT:
        return HttpResponseForbidden('Student access is required.')
    if request.user.email_verified_at is not None:
        messages.info(request, 'Your email address is already verified.')
        return redirect('portal_dashboard', portal='student')
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise Http404('Student profile not found')
    try:
        _send_student_verification_email(request, request.user)
    except (OSError, SMTPException):
        logger.exception('Could not send student email verification')
        messages.error(request, 'We could not send the verification email. Please try again later.')
    else:
        messages.success(request, 'A verification link has been sent to your student email.')
    return redirect('portal_dashboard', portal='student')


def _role_allowed(request, expected_role):
    return request.user.is_superuser or request.user.role == expected_role


def portal_dashboard(request, portal):
    portal, (portal_name, expected_role) = get_portal(portal)
    if not request.user.is_authenticated:
        return redirect('portal_login', portal=portal)
    if not _role_allowed(request, expected_role):
        messages.error(request, 'That page belongs to a different portal.')
        return redirect('home')
    context = {
        'portal_name': portal_name,
        'portal': portal,
        'is_portal_admin': request.user.is_superuser,
    }
    if portal == 'student' and not request.user.is_superuser:
        context['student_profile'] = getattr(request.user, 'student_profile', None)
        context['email_is_verified'] = request.user.email_verified_at is not None
        if context['student_profile']:
            context['student_reviews'] = context['student_profile'].reviews.all()
        context['applications'] = Application.objects.filter(
            student__user=request.user,
        ).select_related('opportunity', 'opportunity__company')
        context['selected_applications'] = context['applications'].filter(
            status=Application.Status.SELECTED,
        )
    if portal == 'college':
        selected_applications = Application.objects.filter(
            status=Application.Status.SELECTED,
        ).select_related(
            'student',
            'student__user',
            'student__college',
            'opportunity',
            'opportunity__company',
        )
        if request.user.is_superuser:
            context['selected_applications'] = selected_applications
            context['pending_colleges'] = CollegeProfile.objects.filter(
                status=CollegeProfile.Status.PENDING,
            ).order_by('created_at')
            context['pending_students'] = StudentProfile.objects.filter(
                status__in=(StudentProfile.Status.PENDING, StudentProfile.Status.RESUBMISSION_REQUIRED),
                user__is_active=True,
                user__email_verified_at__isnull=False,
            ).select_related('user', 'college').order_by('created_at')
            context['unverified_pending_students'] = StudentProfile.objects.filter(
                status__in=(StudentProfile.Status.PENDING, StudentProfile.Status.RESUBMISSION_REQUIRED),
                user__email_verified_at__isnull=True,
            ).count()
        else:
            college_profile = getattr(request.user, 'college_profile', None)
            context['college_profile'] = college_profile
            context['selected_applications'] = (
                selected_applications.filter(student__college=college_profile)
                if college_profile
                else Application.objects.none()
            )
            if college_profile and college_profile.status == CollegeProfile.Status.APPROVED:
                context['pending_students'] = StudentProfile.objects.filter(
                    college=college_profile,
                    status__in=(StudentProfile.Status.PENDING, StudentProfile.Status.RESUBMISSION_REQUIRED),
                    user__is_active=True,
                    user__email_verified_at__isnull=False,
                ).select_related('user').order_by('created_at')
                context['unverified_pending_students'] = StudentProfile.objects.filter(
                    college=college_profile,
                    status__in=(StudentProfile.Status.PENDING, StudentProfile.Status.RESUBMISSION_REQUIRED),
                    user__email_verified_at__isnull=True,
                ).count()
    if portal == 'company' and not request.user.is_superuser:
        company = getattr(request.user, 'company_profile', None)
        context['company_profile'] = company
        if company:
            context['opportunities'] = company.opportunities.all()
            context['applications'] = Application.objects.filter(
                opportunity__company=company,
                student__status=StudentProfile.Status.VERIFIED,
                student__college__status=CollegeProfile.Status.APPROVED,
                student__user__is_active=True,
                student__user__email_verified_at__isnull=False,
            ).select_related('student', 'opportunity')
    return render(request, 'accounts/portal_home.html', context)


@require_POST
def verify_student(request, student_id):
    if not request.user.is_authenticated:
        return redirect('portal_login', portal='college')
    if request.user.is_superuser:
        student_query = StudentProfile.objects.filter(
            user__is_active=True,
            user__email_verified_at__isnull=False,
        ).select_related('college', 'user')
    else:
        college = getattr(request.user, 'college_profile', None)
        if request.user.role != User.Role.COLLEGE or not college or college.status != CollegeProfile.Status.APPROVED:
            return HttpResponseForbidden('Only an approved college can review student profiles.')
        student_query = StudentProfile.objects.filter(
            college=college,
            user__is_active=True,
            user__email_verified_at__isnull=False,
        ).select_related('college', 'user')
    student = get_object_or_404(student_query, pk=student_id)
    new_status = request.POST.get('status')
    allowed = (
        StudentProfile.Status.VERIFIED,
        StudentProfile.Status.REJECTED,
        StudentProfile.Status.RESUBMISSION_REQUIRED,
    )
    reason = request.POST.get('reason', '').strip()
    if new_status not in allowed:
        raise Http404('Verification choice not found')
    if new_status != StudentProfile.Status.VERIFIED and not reason:
        messages.error(request, 'Provide a reason when rejecting a profile or requesting corrections.')
    elif student.status not in (
        StudentProfile.Status.PENDING,
        StudentProfile.Status.RESUBMISSION_REQUIRED,
    ):
        messages.info(request, 'This student is not awaiting review.')
    else:
        student.status = new_status
        student.review_reason = reason if new_status != StudentProfile.Status.VERIFIED else ''
        student.reviewed_by = request.user
        student.reviewed_at = timezone.now()
        student.save(update_fields=('status', 'review_reason', 'reviewed_by', 'reviewed_at', 'updated_at'))
        StudentReview.objects.create(
            student=student,
            reviewer=request.user,
            status=new_status,
            reason=student.review_reason,
        )
        messages.success(request, 'Student profile review recorded.')
    return redirect('portal_dashboard', portal='college')


@require_POST
def review_college(request, college_id):
    if not request.user.is_authenticated:
        return redirect('portal_login', portal='college')
    if not request.user.is_superuser:
        return HttpResponseForbidden('Only an administrator can approve college domains.')
    college = get_object_or_404(CollegeProfile, pk=college_id)
    new_status = request.POST.get('status')
    if new_status not in (CollegeProfile.Status.APPROVED, CollegeProfile.Status.REJECTED):
        raise Http404('Review choice not found')
    college.status = new_status
    college.save(update_fields=['status'])
    messages.success(request, f'{college.name} marked {new_status.lower()}.')
    return redirect('portal_dashboard', portal='college')


def student_profile(request):
    if not request.user.is_authenticated:
        return redirect('portal_login', portal='student')
    if not _role_allowed(request, User.Role.STUDENT):
        return HttpResponseForbidden('Student access is required.')
    if request.user.is_superuser:
        raise Http404('Student profile not found')
    profile = get_object_or_404(StudentProfile, user=request.user)
    form = StudentProfileForm(request.POST or None, instance=profile)
    if request.method == 'POST' and form.is_valid():
        previous_status = profile.status
        updated = form.save()
        if previous_status != StudentProfile.Status.PENDING and updated.status == StudentProfile.Status.RESUBMISSION_REQUIRED:
            StudentReview.objects.create(
                student=updated,
                reviewer=None,
                status=updated.status,
                reason=updated.review_reason,
            )
        messages.success(request, 'Your profile has been updated.')
        return redirect('student_profile')
    return render(request, 'accounts/student_profile.html', {
        'form': form,
        'profile': profile,
        'reviews': profile.reviews.all(),
    })


def opportunity_list(request):
    if not request.user.is_authenticated:
        return redirect('portal_login', portal='student')
    if not _role_allowed(request, User.Role.STUDENT):
        return HttpResponseForbidden('Student access is required.')
    qs = Opportunity.objects.filter(
        status=Opportunity.Status.PUBLISHED,
    ).filter(
        Q(deadline__isnull=True) | Q(deadline__gte=timezone.localdate()),
    ).select_related('company')
    location = request.GET.get('location', '').strip()
    skill = request.GET.get('skill', '').strip()
    if location:
        qs = qs.filter(location__icontains=location)
    if skill:
        qs = qs.filter(required_skills__icontains=skill)
    context = {'opportunities': qs, 'location_filter': location, 'skill_filter': skill}
    if not request.user.is_superuser:
        context['applied_ids'] = set(Application.objects.filter(
            student__user=request.user,
        ).values_list('opportunity_id', flat=True))
    return render(request, 'accounts/opportunities.html', context)


@require_POST
def apply_opportunity(request, opportunity_id):
    if not request.user.is_authenticated:
        return redirect('portal_login', portal='student')
    if request.user.is_superuser or request.user.role != User.Role.STUDENT:
        return HttpResponseForbidden('Only students can apply.')
    student = get_object_or_404(StudentProfile, user=request.user)
    if (
        student.status != StudentProfile.Status.VERIFIED
        or student.college.status != CollegeProfile.Status.APPROVED
        or student.user.email_verified_at is None
    ):
        return HttpResponseForbidden('Verify your email and wait for your college to verify your profile before applying.')
    opportunity = get_object_or_404(
        Opportunity.objects.filter(status=Opportunity.Status.PUBLISHED),
        pk=opportunity_id,
    )
    if opportunity.deadline and opportunity.deadline < timezone.localdate():
        return HttpResponseForbidden('This opportunity has closed.')
    _, created = Application.objects.get_or_create(opportunity=opportunity, student=student)
    if created:
        messages.success(request, 'Your application was submitted.')
    else:
        messages.info(request, 'You have already applied to this opportunity.')
    return redirect('opportunity_list')


def company_opportunity_create(request):
    company = _company_for_request(request)
    if company is None:
        return HttpResponseForbidden('Company access is required.')
    form = OpportunityForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        opportunity = form.save(commit=False)
        opportunity.company = company
        opportunity.save()
        messages.success(request, 'Opportunity saved.')
        return redirect('portal_dashboard', portal='company')
    return render(request, 'accounts/opportunity_form.html', {'form': form})


def company_profile(request):
    company = _company_for_request(request)
    if company is None:
        return HttpResponseForbidden('Company access is required.')
    form = CompanyProfileForm(request.POST or None, instance=company)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Company profile updated.')
        return redirect('portal_dashboard', portal='company')
    return render(request, 'accounts/company_profile.html', {'form': form})


def company_opportunity_edit(request, opportunity_id):
    company = _company_for_request(request)
    if company is None:
        return HttpResponseForbidden('Company access is required.')
    opportunity = get_object_or_404(Opportunity, pk=opportunity_id, company=company)
    form = OpportunityForm(request.POST or None, instance=opportunity)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Opportunity updated.')
        return redirect('portal_dashboard', portal='company')
    return render(request, 'accounts/opportunity_form.html', {'form': form, 'opportunity': opportunity})


def _company_for_request(request):
    if not request.user.is_authenticated or request.user.role != User.Role.COMPANY or request.user.is_superuser:
        return None
    return getattr(request.user, 'company_profile', None)


def company_students(request):
    if _company_for_request(request) is None:
        return HttpResponseForbidden('Company access is required.')
    students = StudentProfile.objects.filter(
        status=StudentProfile.Status.VERIFIED,
        college__status=CollegeProfile.Status.APPROVED,
        user__is_active=True,
        user__email_verified_at__isnull=False,
    ).select_related('college').only(
        'id', 'program', 'location', 'skills', 'qualifications', 'experience', 'college__name',
    )
    location = request.GET.get('location', '').strip()
    skill = request.GET.get('skill', '').strip()
    if location:
        students = students.filter(location__icontains=location)
    if skill:
        students = students.filter(skills__icontains=skill)
    return render(request, 'accounts/company_students.html', {
        'students': students,
        'location_filter': location,
        'skill_filter': skill,
    })


def company_applications(request):
    company = _company_for_request(request)
    if company is None:
        return HttpResponseForbidden('Company access is required.')
    applications = Application.objects.filter(
        opportunity__company=company,
        student__status=StudentProfile.Status.VERIFIED,
        student__college__status=CollegeProfile.Status.APPROVED,
        student__user__is_active=True,
        student__user__email_verified_at__isnull=False,
    ).select_related('student', 'opportunity')
    return render(request, 'accounts/company_applications.html', {
        'applications': applications,
        'status_form': ApplicationStatusForm(),
    })


@require_POST
def update_application(request, application_id):
    company = _company_for_request(request)
    if company is None:
        return HttpResponseForbidden('Company access is required.')
    application = get_object_or_404(
        Application.objects.filter(
            opportunity__company=company,
            student__status=StudentProfile.Status.VERIFIED,
            student__college__status=CollegeProfile.Status.APPROVED,
            student__user__is_active=True,
            student__user__email_verified_at__isnull=False,
        ),
        pk=application_id,
    )
    form = ApplicationStatusForm(request.POST, instance=application)
    if form.is_valid():
        form.save()
        messages.success(request, 'Application status updated.')
    else:
        messages.error(request, 'Choose a valid application status.')
    return redirect('company_applications')


@require_POST
def portal_logout(request):
    logout(request)
    messages.info(request, 'You have signed out.')
    return redirect('home')
