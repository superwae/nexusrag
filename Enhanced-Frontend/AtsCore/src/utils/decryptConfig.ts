import CryptoJS from "crypto-js";

/**
 * Decrypt configuration values using AES decryption
 * @param encryptedValue - The encrypted value with "ENCRYPTED:" prefix
 * @param decryptionKey - The decryption key from the API response
 * @returns Decrypted value or error
 */
export function decryptConfigValue(
  encryptedValue: string,
  decryptionKey?: string
): { success: boolean; value?: string; error?: string } {
  try {
    // Remove the "ENCRYPTED:" prefix if present
    const cleanValue = encryptedValue.replace(/^ENCRYPTED:/, "");

    // Use the provided key, then env variable, then fallback to default key
    const key = decryptionKey || process.env.NEXT_PUBLIC_ADMIN_CONFIG_SECRET || "admin-config-secret-key-2024";

    // Decode the base64 encrypted data
    const encryptedData = CryptoJS.enc.Base64.parse(cleanValue);

    // Extract IV (first 16 bytes) and encrypted content
    const iv = CryptoJS.lib.WordArray.create(encryptedData.words.slice(0, 4));
    const encrypted = CryptoJS.lib.WordArray.create(
      encryptedData.words.slice(4)
    );

    // Create decryption parameters
    const keyWordArray = CryptoJS.enc.Utf8.parse(key);
    const keyHash = CryptoJS.SHA256(keyWordArray);

    // Decrypt the value using AES-CBC
    const decrypted = CryptoJS.AES.decrypt(
      encrypted.toString(CryptoJS.enc.Base64),
      keyHash,
      {
        iv: iv,
        mode: CryptoJS.mode.CBC,
        padding: CryptoJS.pad.Pkcs7,
      }
    );

    // Convert to string
    const decryptedString = decrypted.toString(CryptoJS.enc.Utf8);

    // Check if decryption was successful
    if (!decryptedString) {
      return {
        success: false,
        error: "Decryption failed - invalid key or corrupted data",
      };
    }

    return {
      success: true,
      value: decryptedString,
    };
  } catch (error) {
    return {
      success: false,
      error: `Decryption error: ${
        error instanceof Error ? error.message : "Unknown error"
      }`,
    };
  }
}

/**
 * Check if a value is encrypted (starts with "ENCRYPTED:")
 * @param value - The value to check
 * @returns True if the value appears to be encrypted
 */
export function isEncryptedValue(value: string): boolean {
  return typeof value === "string" && value.startsWith("ENCRYPTED:");
}

/**
 * Get a display value for encrypted fields before decryption
 * @param encryptedValue - The encrypted value
 * @returns A masked display value
 */
export function getEncryptedDisplayValue(encryptedValue: string): string {
  if (!isEncryptedValue(encryptedValue)) {
    return encryptedValue;
  }

  // Extract the encrypted part (after "ENCRYPTED:")
  const encryptedPart = encryptedValue.replace(/^ENCRYPTED:/, "");

  // Show first 8 characters and last 8 characters with dots in between
  if (encryptedPart.length > 16) {
    const start = encryptedPart.substring(0, 8);
    const end = encryptedPart.substring(encryptedPart.length - 8);
    return `ENCRYPTED:${start}...${end}`;
  }

  return "ENCRYPTED:••••••••";
}
