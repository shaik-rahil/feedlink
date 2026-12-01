import random
from django.conf import settings
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from .models import OTPVerification, User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'phone', 'name', 'role', 'language')


class SendOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        phone = request.data.get('phone', '').strip()
        if not phone:
            return Response({'error': 'phone is required'}, status=status.HTTP_400_BAD_REQUEST)

        # In production, send via SMS/WhatsApp provider; in DEBUG return demo OTP.
        otp_code = f'{random.randint(100000, 999999)}'
        OTPVerification.create_otp(phone=phone, otp_code=otp_code)
        payload = {'message': 'OTP sent successfully'}
        if settings.DEBUG:
            payload['dev_otp'] = otp_code
        return Response(payload)


class VerifyOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        phone = request.data.get('phone', '').strip()
        otp_code = request.data.get('otp_code', '').strip()
        name = request.data.get('name', '').strip()
        language = request.data.get('language', 'en')

        otp = (
            OTPVerification.objects.filter(phone=phone, otp_code=otp_code, is_used=False)
            .order_by('-created_at')
            .first()
        )
        if not otp or not otp.is_valid():
            return Response({'error': 'Invalid or expired OTP'}, status=status.HTTP_400_BAD_REQUEST)

        otp.is_used = True
        otp.save(update_fields=['is_used'])

        user, created = User.objects.get_or_create(
            phone=phone,
            defaults={'name': name, 'language': language},
        )
        if not created and language in ('en', 'te', 'hi'):
            user.language = language
            user.save(update_fields=['language'])

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'user': UserSerializer(user).data,
            }
        )


class ProfileView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
