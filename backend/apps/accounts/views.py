from django.contrib.auth import update_session_auth_hash
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenRefreshView

from . import services
from .throttles import (
    LoginEmailThrottle,
    LoginThrottle,
    PasswordChangeThrottle,
    SensitiveEmailThrottle,
    SensitiveThrottle,
    TokenRefreshThrottle,
)
from .serializers import (
    ChangePasswordSerializer,
    EmailSerializer,
    EmailTokenSerializer,
    LoginSerializer,
    MessageSerializer,
    PasswordResetConfirmSerializer,
    RefreshRequestSerializer,
    RegisterSerializer,
    RegistrationResponseSerializer,
    TokenPairSerializer,
    UserProfileSerializer,
)


# Anonymous endpoints never authenticate: a Bearer token must not change how
# they behave or how they are rate limited (SEC-02).
NO_AUTH = ()


class RegisterView(APIView):
    authentication_classes = NO_AUTH
    permission_classes = (AllowAny,)
    throttle_classes = (SensitiveThrottle, SensitiveEmailThrottle)

    @extend_schema(request=RegisterSerializer, responses={201: RegistrationResponseSerializer, 400: OpenApiResponse(description="Validation failure")})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        services.register_user(email=email, password=serializer.validated_data["password"])
        # Identical for new and already-registered addresses (SEC-05); the
        # numeric user id is not exposed either.
        return Response(
            {"message": "Registration received. Check your email to verify your account.", "user": {"email": email}},
            status=status.HTTP_201_CREATED,
        )


class VerifyEmailView(APIView):
    authentication_classes = NO_AUTH
    permission_classes = (AllowAny,)
    throttle_classes = (SensitiveThrottle, SensitiveEmailThrottle)

    @extend_schema(request=EmailTokenSerializer, responses={200: MessageSerializer, 400: OpenApiResponse(description="Invalid, expired, or used token")})
    def post(self, request):
        serializer = EmailTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.verify_email(email=serializer.validated_data["email"], raw_token=serializer.validated_data["token"])
        return Response({"message": "Email verified. You can now log in."})


class ResendVerificationView(APIView):
    authentication_classes = NO_AUTH
    permission_classes = (AllowAny,)
    throttle_classes = (SensitiveThrottle, SensitiveEmailThrottle)

    @extend_schema(request=EmailSerializer, responses={200: MessageSerializer})
    def post(self, request):
        serializer = EmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.resend_verification(email=serializer.validated_data["email"])
        return Response({"message": "If the account needs verification, an email has been sent."})


class LoginView(APIView):
    authentication_classes = NO_AUTH
    permission_classes = (AllowAny,)
    throttle_classes = (LoginThrottle, LoginEmailThrottle)

    @extend_schema(request=LoginSerializer, responses={200: TokenPairSerializer, 400: OpenApiResponse(description="Invalid credentials or unverified account")})
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        return Response(services.create_token_pair(serializer.validated_data["user"]))


class MeView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=UserProfileSerializer)
    def get(self, request):
        return Response(UserProfileSerializer(request.user).data)

    @extend_schema(request=UserProfileSerializer, responses=UserProfileSerializer)
    def patch(self, request):
        serializer = UserProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class LogoutView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=RefreshRequestSerializer, responses={204: None, 400: OpenApiResponse(description="Invalid or revoked refresh token")})
    def post(self, request):
        serializer = RefreshRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.blacklist_refresh_token(serializer.validated_data["refresh"], user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChangePasswordView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (PasswordChangeThrottle,)

    @extend_schema(request=ChangePasswordSerializer, responses={200: MessageSerializer, 400: OpenApiResponse(description="Invalid password")})
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        services.change_password(user=request.user, new_password=serializer.validated_data["new_password"])
        update_session_auth_hash(request, request.user)
        return Response({"message": "Password changed successfully."})


class PasswordResetRequestView(APIView):
    authentication_classes = NO_AUTH
    permission_classes = (AllowAny,)
    throttle_classes = (SensitiveThrottle, SensitiveEmailThrottle)

    @extend_schema(request=EmailSerializer, responses={200: MessageSerializer})
    def post(self, request):
        serializer = EmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.request_password_reset(email=serializer.validated_data["email"])
        return Response({"message": "If an account exists for this email, password reset instructions have been sent."})


class PasswordResetConfirmView(APIView):
    authentication_classes = NO_AUTH
    permission_classes = (AllowAny,)
    throttle_classes = (SensitiveThrottle, SensitiveEmailThrottle)

    @extend_schema(request=PasswordResetConfirmSerializer, responses={200: MessageSerializer, 400: OpenApiResponse(description="Invalid, expired, or used token")})
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        services.reset_password(
            email=data["email"], raw_token=data["token"], new_password=data["new_password"]
        )
        return Response({"message": "Password reset successfully."})


class AccountTokenRefreshView(TokenRefreshView):
    authentication_classes = NO_AUTH
    permission_classes = (AllowAny,)
    throttle_classes = (TokenRefreshThrottle,)
