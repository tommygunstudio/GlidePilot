// Linked only into the bundled Mac app. PyObjC calls these methods in-process.
#import "keychain.h"

@implementation GPKeychain
+ (BOOL)verified {
    // Check the running executable only. main.c has already checked the sealed resources.
    static BOOL ok;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        SecCodeRef code = NULL;
        SecRequirementRef requirement = NULL;
        OSStatus status = SecCodeCopySelf(kSecCSDefaultFlags, &code);
        if (!status) status = SecRequirementCreateWithString(CFSTR("identifier \"local.glidepilot.optic\""),
                                                             kSecCSDefaultFlags, &requirement);
        if (!status) status = SecCodeCheckValidity(code, kSecCSStrictValidate, requirement);
        if (requirement) CFRelease(requirement);
        if (code) CFRelease(code);
        ok = status == errSecSuccess;
    });
    return ok;
}

+ (NSDictionary *)query:(NSString *)provider {
    if (![self verified]) return nil;
    BOOL claude = [provider isEqualToString:@"Anthropic"];
    if (!claude && ![provider isEqualToString:@"OpenAI"]) return nil;
    // Preserve the two service/account pairs created by GlidePilot Start.
    NSString *service = claude ? @"GlidePilot Anthropic API key" : @"GlidePilot OpenAI API key";
#ifdef GP_TEST_NAMESPACE
    service = [@GP_TEST_NAMESPACE stringByAppendingString:service];
#endif
    return @{(__bridge id)kSecClass: (__bridge id)kSecClassGenericPassword,
             (__bridge id)kSecAttrService: service,
             (__bridge id)kSecAttrAccount: claude ? @"ANTHROPIC_API_KEY" : @"OPENAI_API_KEY",
             (__bridge id)kSecAttrSynchronizable: @NO};
}

// Only an absent item returns an empty string. Access errors must never trigger a write.
+ (NSString *)readKey:(NSString *)provider {
    NSMutableDictionary *q = [[self query:provider] mutableCopy];
    if (!q) return nil;
    q[(__bridge id)kSecReturnData] = @YES;
    q[(__bridge id)kSecMatchLimit] = (__bridge id)kSecMatchLimitOne;
    CFTypeRef result = NULL;
    OSStatus rc = SecItemCopyMatching((__bridge CFDictionaryRef)q, &result);
    if (rc == errSecItemNotFound) return @"";
    if (rc != errSecSuccess) return nil;
    NSData *data = CFBridgingRelease(result);
    if (!data.length || data.length > 1024) return nil;
    return [[NSString alloc] initWithData:data encoding:NSASCIIStringEncoding];
}

+ (BOOL)saveKey:(NSString *)key forProvider:(NSString *)provider {
    NSDictionary *q = [self query:provider];
    if (!q || !key.length) return NO;
    NSString *old = [self readKey:provider];
    if (!old) return NO;
    if ([old isEqualToString:key]) return YES;
    NSDictionary *data = @{(__bridge id)kSecValueData: [key dataUsingEncoding:NSUTF8StringEncoding]};
    OSStatus rc;
    if (old.length) {
        rc = SecItemUpdate((__bridge CFDictionaryRef)q, (__bridge CFDictionaryRef)data);
    } else {
        NSMutableDictionary *params = [q mutableCopy];
        [params addEntriesFromDictionary:data];
        params[(__bridge id)kSecAttrLabel] = q[(__bridge id)kSecAttrService];
        rc = SecItemAdd((__bridge CFDictionaryRef)params, NULL);
    }
    return rc == errSecSuccess && [[self readKey:provider] isEqualToString:key];
}

+ (BOOL)forgetKey:(NSString *)provider {
    NSDictionary *q = [self query:provider];
    if (!q) return NO;
    OSStatus rc = SecItemDelete((__bridge CFDictionaryRef)q);
    return rc == errSecSuccess || rc == errSecItemNotFound;
}
@end
