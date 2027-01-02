import re
from urllib.parse import urlparse

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import (
    Application,
    CollegeProfile,
    CompanyProfile,
    Opportunity,
    StudentProfile,
    User,
)


class PortalPageTests(TestCase):
    def test_homepage_links_to_all_portals(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        for portal in ('student', 'college', 'company'):
            with self.subTest(portal=portal):
                self.assertContains(
                    response,
                    reverse('portal_entry', kwargs={'portal': portal}),
                )

    def test_each_portal_offers_registration_and_sign_in(self):
        for portal in ('student', 'college', 'company'):
            with self.subTest(portal=portal):
                entry = self.client.get(reverse('portal_entry', kwargs={'portal': portal}))
                self.assertEqual(entry.status_code, 200)
                self.assertContains(entry, reverse('portal_login', kwargs={'portal': portal}))
                self.assertContains(entry, reverse('portal_register', kwargs={'portal': portal}))
                self.assertEqual(
                    self.client.get(reverse('portal_login', kwargs={'portal': portal})).status_code,
                    200,
                )
                self.assertEqual(
                    self.client.get(reverse('portal_register', kwargs={'portal': portal})).status_code,
                    200,
                )


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class StudentRegistrationTests(TestCase):
    def setUp(self):
        self.college_user = User.objects.create_user(
            username='college-one',
            email='staff@one.edu',
            password='College-password-123!',
            role=User.Role.COLLEGE,
        )
        self.college = CollegeProfile.objects.create(
            user=self.college_user,
            name='One University',
            domain='one.edu',
            status=CollegeProfile.Status.APPROVED,
        )

    def registration_data(self, email='person@one.edu', student_id='S-1'):
        return {
            'username': 'student-' + student_id.lower().replace('-', ''),
            'first_name': 'Test',
            'last_name': 'Student',
            'email': email,
            'student_id': student_id,
            'program': 'Computer Science',
            'password1': 'Long-safe-password-812!',
            'password2': 'Long-safe-password-812!',
        }

    def test_unapproved_and_personal_domains_cannot_register(self):
        CollegeProfile.objects.create(
            user=User.objects.create_user(
                username='pending-college', email='staff@pending.edu',
                password='College-password-123!', role=User.Role.COLLEGE,
            ),
            name='Pending University',
            domain='pending.edu',
            status=CollegeProfile.Status.PENDING,
        )
        CollegeProfile.objects.create(
            user=User.objects.create_user(
                username='rejected-college', email='staff@rejected.edu',
                password='College-password-123!', role=User.Role.COLLEGE,
            ),
            name='Rejected University',
            domain='rejected.edu',
            status=CollegeProfile.Status.REJECTED,
        )
        for email in (
            'person@unknown.edu',
            'person@pending.edu',
            'person@rejected.edu',
            'person@gmail.com',
        ):
            with self.subTest(email=email):
                response = self.client.post(
                    reverse('portal_register', kwargs={'portal': 'student'}),
                    self.registration_data(email=email, student_id=email),
                )
                self.assertEqual(response.status_code, 200)
                self.assertFalse(User.objects.filter(email=email).exists())

    def test_approved_domain_registers_active_student_for_college_review(self):
        response = self.client.post(
            reverse('portal_register', kwargs={'portal': 'student'}),
            self.registration_data(),
        )
        self.assertRedirects(response, reverse('portal_login', kwargs={'portal': 'student'}))
        student_user = User.objects.get(email='person@one.edu')
        profile = StudentProfile.objects.get(user=student_user)
        self.assertEqual(profile.college, self.college)
        self.assertTrue(student_user.is_active)
        self.assertIsNotNone(student_user.email_verified_at)
        self.client.force_login(self.college_user)
        dashboard = self.client.get(reverse('portal_dashboard', kwargs={'portal': 'college'}))
        self.assertContains(dashboard, 'person@one.edu')
        self.assertEqual(profile.status, StudentProfile.Status.PENDING)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend')
    def test_console_email_backend_does_not_block_project_student_registration(self):
        response = self.client.post(
            reverse('portal_register', kwargs={'portal': 'student'}),
            self.registration_data(),
        )
        self.assertRedirects(response, reverse('portal_login', kwargs={'portal': 'student'}))
        student = User.objects.get(email='person@one.edu')
        self.assertTrue(student.is_active)
        self.assertIsNotNone(student.email_verified_at)

    def test_college_domain_requires_superuser_approval(self):
        response = self.client.post(
            reverse('portal_register', kwargs={'portal': 'college'}),
            {
                'college_name': 'New University',
                'username': 'new-college',
                'first_name': 'College',
                'last_name': 'Admin',
                'email': 'registrar@new.edu',
                'password1': 'Long-safe-password-812!',
                'password2': 'Long-safe-password-812!',
            },
        )
        self.assertRedirects(response, reverse('portal_login', kwargs={'portal': 'college'}))
        new_college = CollegeProfile.objects.get(domain='new.edu')
        self.assertEqual(new_college.status, CollegeProfile.Status.PENDING)
        student_data = self.registration_data(email='new-student@new.edu', student_id='NEW-1')
        response = self.client.post(
            reverse('portal_register', kwargs={'portal': 'student'}),
            student_data,
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email='new-student@new.edu').exists())

        admin = User.objects.create_superuser(
            username='platform-admin',
            email='admin@akcelerate.example',
            password='Admin-password-812!',
        )
        self.client.force_login(admin)
        response = self.client.post(
            reverse('review_college', kwargs={'college_id': new_college.pk}),
            {'status': CollegeProfile.Status.APPROVED},
        )
        self.assertRedirects(response, reverse('portal_dashboard', kwargs={'portal': 'college'}))
        self.client.logout()
        response = self.client.post(
            reverse('portal_register', kwargs={'portal': 'student'}),
            student_data,
        )
        self.assertRedirects(response, reverse('portal_login', kwargs={'portal': 'student'}))
        self.assertTrue(User.objects.get(email='new-student@new.edu').is_active)

    def test_company_registration_creates_company_profile(self):
        response = self.client.post(
            reverse('portal_register', kwargs={'portal': 'company'}),
            {
                'company_name': 'Hiring Company',
                'website': 'https://company.example',
                'username': 'hiring-company',
                'first_name': 'Hiring',
                'last_name': 'Manager',
                'email': 'hr@company.example',
                'password1': 'Long-safe-password-812!',
                'password2': 'Long-safe-password-812!',
            },
        )
        self.assertRedirects(response, reverse('portal_login', kwargs={'portal': 'company'}))
        user = User.objects.get(email='hr@company.example')
        self.assertEqual(user.role, User.Role.COMPANY)
        self.assertEqual(user.company_profile.name, 'Hiring Company')


class RecruitmentPermissionTests(TestCase):
    def setUp(self):
        self.college_user = User.objects.create_user(
            username='reviewer', email='reviewer@school.edu',
            password='College-password-123!', role=User.Role.COLLEGE,
        )
        self.college = CollegeProfile.objects.create(
            user=self.college_user, name='School', domain='school.edu',
            status=CollegeProfile.Status.APPROVED,
        )
        self.other_college_user = User.objects.create_user(
            username='other-reviewer', email='reviewer@other.edu',
            password='College-password-123!', role=User.Role.COLLEGE,
        )
        self.other_college = CollegeProfile.objects.create(
            user=self.other_college_user, name='Other School', domain='other.edu',
            status=CollegeProfile.Status.APPROVED,
        )
        self.student_user = User.objects.create_user(
            username='student', email='student@school.edu',
            password='Student-password-123!', role=User.Role.STUDENT,
            first_name='Taylor', last_name='Student',
            email_verified_at=timezone.now(),
        )
        self.student = StudentProfile.objects.create(
            user=self.student_user, college=self.college, student_id='PRIVATE-ID',
            program='Engineering', status=StudentProfile.Status.PENDING,
            skills='Python', location='Auckland', experience='Software engineering intern',
        )
        self.company_user = User.objects.create_user(
            username='company', email='hr@company.example',
            password='Company-password-123!', role=User.Role.COMPANY,
        )
        self.company = CompanyProfile.objects.create(user=self.company_user, name='Example Inc')

    def test_only_matching_college_can_review_and_student_cannot_self_verify(self):
        self.client.force_login(self.college_user)
        dashboard = self.client.get(reverse('portal_dashboard', kwargs={'portal': 'college'}))
        self.assertContains(dashboard, 'student@school.edu')

        self.client.force_login(self.other_college_user)
        response = self.client.post(
            reverse('verify_student', kwargs={'student_id': self.student.pk}),
            {'status': StudentProfile.Status.VERIFIED},
        )
        self.assertEqual(response.status_code, 404)
        self.student.refresh_from_db()
        self.assertEqual(self.student.status, StudentProfile.Status.PENDING)

        self.client.force_login(self.student_user)
        response = self.client.post(
            reverse('verify_student', kwargs={'student_id': self.student.pk}),
            {'status': StudentProfile.Status.VERIFIED},
        )
        self.assertEqual(response.status_code, 403)
        self.student.refresh_from_db()
        self.assertEqual(self.student.status, StudentProfile.Status.PENDING)

        self.client.force_login(self.college_user)
        response = self.client.post(
            reverse('verify_student', kwargs={'student_id': self.student.pk}),
            {'status': StudentProfile.Status.RESUBMISSION_REQUIRED, 'reason': 'Please correct the program.'},
        )
        self.assertRedirects(response, reverse('portal_dashboard', kwargs={'portal': 'college'}))
        self.student.refresh_from_db()
        self.assertEqual(self.student.status, StudentProfile.Status.RESUBMISSION_REQUIRED)
        self.assertEqual(self.student.reviewed_by, self.college_user)
        self.assertEqual(self.student.reviews.get().reason, 'Please correct the program.')

    def test_year_of_study_change_requires_college_review(self):
        self.student.status = StudentProfile.Status.VERIFIED
        self.student.save(update_fields=['status'])
        self.client.force_login(self.student_user)

        response = self.client.post(reverse('student_profile'), {
            'student_id': self.student.student_id,
            'program': self.student.program,
            'year_of_study': 'Final year',
            'location': self.student.location,
            'skills': self.student.skills,
            'qualifications': self.student.qualifications,
            'experience': self.student.experience,
        })

        self.assertRedirects(response, reverse('student_profile'))
        self.student.refresh_from_db()
        self.assertEqual(self.student.year_of_study, 'Final year')
        self.assertEqual(self.student.status, StudentProfile.Status.RESUBMISSION_REQUIRED)
        self.client.force_login(self.college_user)
        response = self.client.get(reverse('portal_dashboard', kwargs={'portal': 'college'}))
        self.assertContains(response, 'College year: Final year')

    def test_college_dashboard_shows_unique_selected_student_progress(self):
        another_student_user = User.objects.create_user(
            username='another-student',
            email='another@school.edu',
            password='Student-password-123!',
            role=User.Role.STUDENT,
            email_verified_at=timezone.now(),
        )
        StudentProfile.objects.create(
            user=another_student_user,
            college=self.college,
            student_id='S-2',
            program='Science',
        )
        first_opportunity = Opportunity.objects.create(
            company=self.company,
            title='First role',
            description='First role.',
        )
        second_opportunity = Opportunity.objects.create(
            company=self.company,
            title='Second role',
            description='Second role.',
        )
        Application.objects.create(
            opportunity=first_opportunity,
            student=self.student,
            status=Application.Status.SELECTED,
        )
        self.student.status = StudentProfile.Status.VERIFIED
        self.student.save(update_fields=['status'])
        Application.objects.create(
            opportunity=second_opportunity,
            student=self.student,
            status=Application.Status.SELECTED,
        )

        self.client.force_login(self.college_user)
        response = self.client.get(reverse('portal_dashboard', kwargs={'portal': 'college'}))

        self.assertEqual(response.context['student_count'], 2)
        self.assertEqual(response.context['selected_student_count'], 1)
        self.assertEqual(response.context['selection_percentage'], 50)
        self.assertContains(response, '1 of 2 students selected by companies')
        self.assertContains(response, '50 percent of registered students have been selected')

    def test_college_dashboard_progress_is_zero_without_students(self):
        self.student.delete()
        self.client.force_login(self.college_user)

        response = self.client.get(reverse('portal_dashboard', kwargs={'portal': 'college'}))

        self.assertEqual(response.context['student_count'], 0)
        self.assertEqual(response.context['selected_student_count'], 0)
        self.assertEqual(response.context['selection_percentage'], 0)
        self.assertContains(response, '0 of 0 students selected by companies')

    def test_company_directory_hides_unverified_and_private_student_data(self):
        self.client.force_login(self.company_user)
        url = reverse('company_students')
        for status in (
            StudentProfile.Status.PENDING,
            StudentProfile.Status.REJECTED,
            StudentProfile.Status.RESUBMISSION_REQUIRED,
        ):
            self.student.status = status
            self.student.save(update_fields=['status'])
            with self.subTest(status=status):
                self.assertNotContains(self.client.get(url), 'Engineering')
        self.student.status = StudentProfile.Status.VERIFIED
        self.student.save(update_fields=['status'])
        response = self.client.get(url)
        self.assertContains(response, 'Taylor Student')
        self.assertContains(response, 'School')
        self.assertContains(response, 'Engineering')
        self.assertContains(response, 'Python')
        self.assertContains(response, 'Auckland')
        self.assertContains(response, 'Software engineering intern')
        self.assertNotContains(response, 'student@school.edu')
        self.assertNotContains(response, 'PRIVATE-ID')

    def test_existing_unverified_student_remains_visible_for_college_review(self):
        self.student.status = StudentProfile.Status.VERIFIED
        self.student.save(update_fields=['status'])
        self.student_user.email_verified_at = None
        self.student_user.save(update_fields=['email_verified_at'])
        opportunity = Opportunity.objects.create(
            company=self.company,
            title='Email verification required',
            description='A published role.',
            status=Opportunity.Status.PUBLISHED,
        )
        self.student_user.is_active = True
        self.student_user.save(update_fields=['is_active'])

        self.client.force_login(self.student_user)
        response = self.client.post(reverse('apply_opportunity', kwargs={'opportunity_id': opportunity.pk}))
        self.assertRedirects(response, reverse('opportunity_list'))
        self.assertTrue(Application.objects.filter(opportunity=opportunity).exists())
        self.client.force_login(self.company_user)
        self.assertContains(self.client.get(reverse('company_students')), 'Engineering')

    def test_students_cannot_access_company_functions(self):
        self.client.force_login(self.student_user)
        self.assertEqual(self.client.get(reverse('company_students')).status_code, 403)
        self.assertEqual(self.client.get(reverse('company_applications')).status_code, 403)

    def test_profile_changes_require_review_and_company_directory_hides_again(self):
        self.student.status = StudentProfile.Status.VERIFIED
        self.student.save(update_fields=['status'])
        self.client.force_login(self.student_user)
        response = self.client.post(reverse('student_profile'), {
            'student_id': 'NEW-ID',
            'program': self.student.program,
            'location': self.student.location,
            'skills': self.student.skills,
            'qualifications': '',
        })
        self.assertRedirects(response, reverse('student_profile'))
        self.student.refresh_from_db()
        self.assertEqual(self.student.status, StudentProfile.Status.RESUBMISSION_REQUIRED)
        self.assertEqual(self.student.reviews.count(), 1)
        self.client.force_login(self.company_user)
        self.assertNotContains(self.client.get(reverse('company_students')), 'Engineering')

    def test_experience_change_alone_requires_college_review(self):
        self.student.status = StudentProfile.Status.VERIFIED
        self.student.save(update_fields=['status'])
        self.client.force_login(self.student_user)
        response = self.client.post(reverse('student_profile'), {
            'student_id': self.student.student_id,
            'program': self.student.program,
            'year_of_study': self.student.year_of_study,
            'location': self.student.location,
            'skills': self.student.skills,
            'qualifications': self.student.qualifications,
            'experience': 'Summer software engineering internship',
        })
        self.assertRedirects(response, reverse('student_profile'))
        self.student.refresh_from_db()
        self.assertEqual(self.student.experience, 'Summer software engineering internship')
        self.assertEqual(self.student.status, StudentProfile.Status.RESUBMISSION_REQUIRED)

    def test_selection_notifies_student_and_only_their_college(self):
        self.student.status = StudentProfile.Status.VERIFIED
        self.student.save(update_fields=['status'])
        opportunity = Opportunity.objects.create(
            company=self.company,
            title='Graduate Engineer',
            description='Join the team.',
            status=Opportunity.Status.PUBLISHED,
        )
        application = Application.objects.create(opportunity=opportunity, student=self.student)

        other_student_user = User.objects.create_user(
            username='outside-student',
            email='outside@other.edu',
            password='Student-password-123!',
            role=User.Role.STUDENT,
            email_verified_at=timezone.now(),
        )
        other_student = StudentProfile.objects.create(
            user=other_student_user,
            college=self.other_college,
            student_id='OTHER-1',
            program='Mathematics',
            status=StudentProfile.Status.VERIFIED,
        )
        Application.objects.create(
            opportunity=opportunity,
            student=other_student,
            status=Application.Status.SELECTED,
        )

        self.client.force_login(self.company_user)
        response = self.client.post(
            reverse('update_application', kwargs={'application_id': application.pk}),
            {'status': Application.Status.SELECTED},
        )
        self.assertRedirects(response, reverse('company_applications'))

        self.client.force_login(self.student_user)
        response = self.client.get(reverse('portal_dashboard', kwargs={'portal': 'student'}))
        self.assertContains(response, 'You have been selected')
        self.assertContains(response, 'Example Inc')
        self.assertContains(response, 'Graduate Engineer')

        self.client.force_login(self.college_user)
        response = self.client.get(reverse('portal_dashboard', kwargs={'portal': 'college'}))
        self.assertContains(response, 'Students selected by companies')
        self.assertContains(response, 'Example Inc')
        self.assertContains(response, 'student')
        self.assertNotContains(response, 'outside-student')

    def test_opportunity_application_and_status_workflow(self):
        self.student.status = StudentProfile.Status.VERIFIED
        self.student.save(update_fields=['status'])
        self.client.force_login(self.company_user)
        response = self.client.post(reverse('company_opportunity_create'), {
            'title': 'Graduate Engineer',
            'description': 'Join the team.',
            'required_skills': 'Python',
            'qualifications': 'Degree',
            'eligibility': 'Graduates',
            'location': 'Auckland',
            'status': Opportunity.Status.PUBLISHED,
        })
        self.assertRedirects(response, reverse('portal_dashboard', kwargs={'portal': 'company'}))
        opportunity = Opportunity.objects.get(company=self.company)

        self.client.force_login(self.student_user)
        response = self.client.get(reverse('opportunity_list'))
        self.assertContains(response, opportunity.title)
        self.client.post(reverse('apply_opportunity', kwargs={'opportunity_id': opportunity.pk}))
        application = Application.objects.get(opportunity=opportunity, student=self.student)

        self.client.force_login(self.company_user)
        response = self.client.get(reverse('company_applications'))
        self.assertContains(response, opportunity.title)
        self.assertContains(response, 'Taylor Student')
        self.assertContains(response, 'School')
        self.assertContains(response, 'Python')
        self.assertNotContains(response, 'student@school.edu')
        self.assertNotContains(response, 'PRIVATE-ID')
        response = self.client.post(
            reverse('update_application', kwargs={'application_id': application.pk}),
            {'status': Application.Status.SHORTLISTED},
        )
        self.assertRedirects(response, reverse('company_applications'))
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.SHORTLISTED)

    def test_company_cannot_edit_another_company_opportunity(self):
        other_user = User.objects.create_user(
            username='other-company', email='other@company.example',
            password='Company-password-123!', role=User.Role.COMPANY,
        )
        other_company = CompanyProfile.objects.create(user=other_user, name='Other Inc')
        opportunity = Opportunity.objects.create(
            company=other_company, title='Private role', description='Private',
        )
        self.client.force_login(self.company_user)
        response = self.client.get(
            reverse('company_opportunity_edit', kwargs={'opportunity_id': opportunity.pk}),
        )
        self.assertEqual(response.status_code, 404)

    def test_company_cannot_update_another_company_application(self):
        other_user = User.objects.create_user(
            username='other-company', email='other@company.example',
            password='Company-password-123!', role=User.Role.COMPANY,
        )
        other_company = CompanyProfile.objects.create(user=other_user, name='Other Inc')
        opportunity = Opportunity.objects.create(
            company=other_company, title='Private role', description='Private',
            status=Opportunity.Status.PUBLISHED,
        )
        self.student.status = StudentProfile.Status.VERIFIED
        self.student.save(update_fields=['status'])
        application = Application.objects.create(opportunity=opportunity, student=self.student)
        self.client.force_login(self.company_user)
        response = self.client.post(
            reverse('update_application', kwargs={'application_id': application.pk}),
            {'status': Application.Status.SELECTED},
        )
        self.assertEqual(response.status_code, 404)
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.SUBMITTED)


class EmailVerificationExpiryTests(TestCase):
    def test_password_reset_page_is_available(self):
        response = self.client.get(reverse('password_reset'))
        self.assertEqual(response.status_code, 200)

    def test_project_student_account_can_login(self):
        user = User.objects.create_user(
            username='inactive', email='inactive@school.edu',
            password='Student-password-123!', role=User.Role.STUDENT,
            is_active=True,
            email_verified_at=timezone.now(),
        )
        self.client.post(
            reverse('portal_login', kwargs={'portal': 'student'}),
            {'username': user.username, 'password': 'Student-password-123!'},
        )
        self.assertTrue('_auth_user_id' in self.client.session)
