# Hasło administratora panelu

Konto administratora ma login **`admin`** i osobne hasło. Ustawia się je wyłącznie w powłoce usługi panelu na Railway. Zmiana hasła w Ustawieniach panelu dotyczy tylko wspólnego konta przychodni.

## Pierwsze ustawienie hasła

1. Na swoim komputerze otwórz terminal w katalogu tego repozytorium. Railway CLI musi być zalogowane i połączone z projektem PR011-Tatravet.
2. Połącz się z **usługą panelu `PR011-Tatravet`**, a nie z usługą agenta LiveKit ani bazą PostgreSQL:

   ```bash
   railway ssh --service PR011-Tatravet
   ```

3. W otwartej powłoce usługi uruchom poniższe polecenia. Przy prośbie o hasło wpisz własne hasło długości 12–256 znaków. Wpisywane znaki nie będą widoczne:

   ```bash
   bash
   read -r -s -p 'Nowe hasło administratora: ' ADMIN_PASSWORD
   echo
   export ADMIN_PASSWORD
   npm run account:admin
   unset ADMIN_PASSWORD
   ```

4. Po komunikacie `Admin account created/reset; admin sessions revoked.` można zalogować się do panelu loginem `admin` i nowym hasłem. Aby opuścić powłokę, wpisz `exit` dwa razy.

## Późniejsza zmiana hasła

Ponownie otwórz terminal w katalogu repozytorium i połącz się z tą samą usługą:

```bash
railway ssh --service PR011-Tatravet
```

Następnie w powłoce usługi wykonaj:

```bash
bash
read -r -s -p 'Nowe hasło administratora: ' ADMIN_PASSWORD
echo
export ADMIN_PASSWORD
npm run account:admin
unset ADMIN_PASSWORD
```

Polecenie zastępuje hash hasła administratora i wylogowuje jego dotychczasowe sesje. Hasło oraz sesje konta przychodni pozostają bez zmian. Nowego hasła nie należy wpisywać do czatu, umieszczać w poleceniu, zapisywać w repozytorium ani dodawać na stałe do Railway Variables; najlepiej zachować je w osobistym menedżerze haseł.
