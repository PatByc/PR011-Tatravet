import "dotenv/config";
import argon2 from "argon2";
import { db } from "../lib/db";
import { ADMIN_USERNAME } from "../lib/account-roles";

const passwordRequirement = "ADMIN_PASSWORD must contain 12–256 characters.";
const reservedLoginError = "Reserved admin login is already in use by another account.";

async function main() {
  const password = process.env.ADMIN_PASSWORD;
  if (!password || password.length < 12 || password.length > 256)
    throw new Error(passwordRequirement);

  const passwordHash = await argon2.hash(password);
  await db.$transaction(async (tx) => {
    const existing = await tx.user.findUnique({ where: { username: ADMIN_USERNAME } });
    if (existing && existing.role !== "ADMIN")
      throw new Error(reservedLoginError);
    const admin = existing
      ? await tx.user.update({ where: { id: existing.id }, data: { passwordHash } })
      : await tx.user.create({ data: { username: ADMIN_USERNAME, passwordHash, role: "ADMIN" } });
    await tx.session.deleteMany({ where: { userId: admin.id } });
  });
  console.log("Admin account created/reset; admin sessions revoked.");
}

main()
  .catch((error) => {
    console.error(error instanceof Error && [passwordRequirement, reservedLoginError].includes(error.message)
      ? error.message
      : "Admin account setup failed. Check the password length, database connection, and migration state.");
    process.exitCode = 1;
  })
  .finally(() => db.$disconnect());
