# Procedimiento de recuperación del segundo factor

Aplica cuando una persona perdió su aplicación de autenticación. Estado: **propuesta operativa**; los medios concretos de verificación de identidad (paso 2) debe aprobarlos el responsable del producto.

## 1. Primero, lo que la persona puede hacer sola

| Situación | Solución |
|---|---|
| Conserva un código de respaldo | Ingresa con él en lugar del código de la aplicación (sirve una sola vez) |
| Está dentro de su cuenta y quedan pocos códigos | En **Seguridad de la cuenta** genera códigos nuevos con un código de la aplicación; los anteriores dejan de valer |
| Olvidó la contraseña | Usa «¿Olvidaste tu contraseña?». **Esto no quita el segundo factor** |

## 2. Restablecimiento por la plataforma (cuentas de restaurante)

Solo si no le quedan ni aplicación ni códigos.

1. **Registrar la solicitud**: quién la hace, por qué canal, fecha.
2. **Verificar la identidad fuera del canal por el que llegó la solicitud.** No basta con que escriba desde su correo (un correo comprometido es justo el riesgo). Exigir al menos dos de:
   - llamada al teléfono registrado en el alta del restaurante;
   - confirmación de **otro** propietario o administrador del mismo restaurante;
   - verificación presencial o videollamada con documento, en el caso del propietario único.
3. **Restablecer**: un superadministrador, en la consola → *Cuentas*, escribe el correo y el motivo, citando cómo se verificó (p. ej. «Llamada al teléfono registrado + confirmación de la administradora»).
4. El sistema: desactiva el segundo factor, **cierra todas las sesiones**, registra la acción en la auditoría de plataforma y envía un aviso al correo de la cuenta.
5. La persona ingresa con su contraseña. Si es propietaria o administradora, no tendrá permisos hasta activar el segundo factor de nuevo.
6. Si sospecha que alguien más tuvo acceso, además restablece su contraseña.

**Nunca**: restablecer por una petición urgente sin verificar, pedir a la persona su contraseña o un código, ni desactivar la exigencia global (`MFA_REQUIRED_FOR_ADMINS`).

## 3. Personal de la plataforma

No tiene códigos de respaldo ni restablecimiento por API. Alguien con acceso al servidor ejecuta:

```bash
python manage.py reset_platform_second_factor --email persona@ejemplo.com --reason "..."
```

Muestra una sola vez la nueva dirección `otpauth://`, cierra las sesiones de esa cuenta y queda en la auditoría. Debe haber al menos **dos** superadministradores para que ninguno dependa de sí mismo.

## 4. Revisión

Cada restablecimiento aparece en la auditoría con la acción `identity.reset_second_factor` o `platform_user.reset_second_factor`. Revisarlos periódicamente.
