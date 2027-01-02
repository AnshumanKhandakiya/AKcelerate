from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import (
    Application,
    CollegeProfile,
    CompanyProfile,
    Opportunity,
    StudentProfile,
    User,
)


PERSONAL_EMAIL_DOMAINS = {
    'gmail.com', 'googlemail.com', 'yahoo.com', 'yahoo.co.in', 'yahoo.co.uk',
    'outlook.com', 'hotmail.com', 'live.com', 'msn.com', 'icloud.com',
    'me.com', 'mac.com', 'aol.com', 'proton.me', 'protonmail.com', 'mail.com',
    'gmx.com', 'gmx.net', 'yandex.com', 'yandex.ru', 'zoho.com', 'fastmail.com',
    'tutanota.com', 'tuta.com', 'qq.com', '163.com', '126.com', 'naver.com',
    'daum.net', 'rediffmail.com', 'web.de', 'freenet.de', 'seznam.cz',
    'inbox.ru', 'rambler.ru', 'bol.com.br',
}


class PortalRegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields(('username', 'first_name', 'last_name', 'email', 'password1', 'password2'))

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()


class StudentRegistrationForm(PortalRegistrationForm):
    student_id = forms.CharField(max_length=50, label='Student ID or enrollment number')
    program = forms.CharField(max_length=150, label='Course or program')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields((
            'username', 'first_name', 'last_name', 'email',
            'student_id', 'program', 'password1', 'password2',
        ))

    def clean_email(self):
        email = super().clean_email()
        domain = email.rsplit('@', 1)[-1]
        if domain in PERSONAL_EMAIL_DOMAINS:
            raise forms.ValidationError('Use your college-issued email address.')
        college_exists = CollegeProfile.objects.filter(
            domain=domain,
            status=CollegeProfile.Status.APPROVED,
        ).exists()
        if not college_exists:
            raise forms.ValidationError(
                'This college email domain is not approved yet. Ask your college to register and wait for approval.'
            )
        return email

    def clean_student_id(self):
        student_id = self.cleaned_data['student_id'].strip()
        email = self.cleaned_data.get('email', '')
        if email:
            domain = email.rsplit('@', 1)[-1]
            college = CollegeProfile.objects.filter(
                domain=domain,
                status=CollegeProfile.Status.APPROVED,
            ).first()
            if college and StudentProfile.objects.filter(college=college, student_id__iexact=student_id).exists():
                raise forms.ValidationError('That student ID is already registered for this college.')
        return student_id


class CollegeRegistrationForm(PortalRegistrationForm):
    college_name = forms.CharField(max_length=200, label='College or university name')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields((
            'college_name', 'username', 'first_name', 'last_name',
            'email', 'password1', 'password2',
        ))

    def clean_college_name(self):
        return self.cleaned_data['college_name'].strip()

    def clean_email(self):
        email = super().clean_email()
        domain = email.rsplit('@', 1)[-1]
        if domain in PERSONAL_EMAIL_DOMAINS:
            raise forms.ValidationError('Use an official college email domain.')
        if CollegeProfile.objects.filter(domain=domain).exists():
            raise forms.ValidationError('This email domain is already registered for a college.')
        return email


class CompanyRegistrationForm(PortalRegistrationForm):
    company_name = forms.CharField(max_length=200, label='Company name')
    website = forms.URLField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields((
            'company_name', 'website', 'username', 'first_name',
            'last_name', 'email', 'password1', 'password2',
        ))


class StudentProfileForm(forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = (
            'student_id', 'program', 'year_of_study', 'location',
            'skills', 'qualifications', 'experience',
        )
        labels = {
            'year_of_study': 'College year',
            'skills': 'Skills learned',
        }
        help_texts = {
            'year_of_study': 'For example, Year 2 or Final year.',
            'skills': 'List skills you have learned, separated by commas or on separate lines.',
        }
        widgets = {
            'skills': forms.Textarea(attrs={'rows': 3}),
            'qualifications': forms.Textarea(attrs={'rows': 3}),
            'experience': forms.Textarea(attrs={'rows': 4}),
        }

    def clean_student_id(self):
        student_id = self.cleaned_data['student_id'].strip()
        duplicates = StudentProfile.objects.filter(
            college=self.instance.college,
            student_id__iexact=student_id,
        ).exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError('That student ID is already registered for this college.')
        return student_id


class OpportunityForm(forms.ModelForm):
    class Meta:
        model = Opportunity
        fields = (
            'title', 'description', 'required_skills', 'qualifications',
            'eligibility', 'location', 'deadline', 'status',
        )
        widgets = {
            'description': forms.Textarea(attrs={'rows': 5}),
            'required_skills': forms.Textarea(attrs={'rows': 3}),
            'qualifications': forms.Textarea(attrs={'rows': 3}),
            'eligibility': forms.Textarea(attrs={'rows': 3}),
            'deadline': forms.DateInput(attrs={'type': 'date'}),
        }


class ApplicationStatusForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ('status',)


class CompanyProfileForm(forms.ModelForm):
    class Meta:
        model = CompanyProfile
        fields = ('name', 'website', 'description')
        widgets = {'description': forms.Textarea(attrs={'rows': 4})}
