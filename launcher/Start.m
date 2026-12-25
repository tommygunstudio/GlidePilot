#import <Cocoa/Cocoa.h>
#import <Security/Security.h>

static NSString * const Service=@"GlidePilot OpenAI API key";
static NSString * const ClaudeService=@"GlidePilot Anthropic API key";
static NSString * const ClaudeAccount=@"ANTHROPIC_API_KEY";
static NSString * const Account=@"OPENAI_API_KEY";
static NSString * const Bundle=@"local.glidepilot.optic";
static NSURL *destination(void) {
    return [[[NSBundle mainBundle].bundleURL URLByDeletingLastPathComponent] URLByAppendingPathComponent:@"GlidePilot.app" isDirectory:YES];
}

// Only provide the credential to the original sealed build, never another copy by name.
static BOOL verified(void) {
    NSURL *url=destination();
    NSNumber *link=nil;
    if (![url getResourceValue:&link forKey:NSURLIsSymbolicLinkKey error:nil] || link.boolValue) return NO;
    SecStaticCodeRef code=NULL; SecRequirementRef req=NULL;
    OSStatus rc=SecStaticCodeCreateWithPath((__bridge CFURLRef)url,kSecCSDefaultFlags,&code);
    if (!rc) rc=SecRequirementCreateWithString(CFSTR("identifier \"local.glidepilot.optic\" and cdhash H\"2ec70b25618608f2e9fd0049f3a650e1bab153ce\""),0,&req);
    if (!rc) rc=SecStaticCodeCheckValidity(code,kSecCSStrictValidate|kSecCSCheckAllArchitectures,req);
    if (req) CFRelease(req);
    if (code) CFRelease(code);
    return rc==errSecSuccess;
}

static NSDictionary *query(NSString *service) {
    return @{(__bridge id)kSecClass:(__bridge id)kSecClassGenericPassword,
             (__bridge id)kSecAttrService:service,(__bridge id)kSecAttrAccount:([service isEqualToString:ClaudeService]?ClaudeAccount:Account),
             (__bridge id)kSecAttrSynchronizable:@NO};
}
static OSStatus loadKey(NSString *service,NSString **value) {
    NSMutableDictionary *q=[query(service) mutableCopy];
    q[(__bridge id)kSecReturnData]=@YES;
    q[(__bridge id)kSecMatchLimit]=(__bridge id)kSecMatchLimitOne;
    CFTypeRef out=NULL;
    OSStatus rc=SecItemCopyMatching((__bridge CFDictionaryRef)q,&out);
    if (rc) return rc;
    NSData *data=CFBridgingRelease(out);
    *value=[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    return *value ? noErr:errSecDecode;
}
static OSStatus saveKey(NSString *service,NSString *v,BOOL replace) {
    NSDictionary *q=query(service);
    NSDictionary *data=@{(__bridge id)kSecValueData:[v dataUsingEncoding:NSUTF8StringEncoding]};
    if (replace) return SecItemUpdate((__bridge CFDictionaryRef)q,(__bridge CFDictionaryRef)data);
    NSMutableDictionary *params=[q mutableCopy];
    [params addEntriesFromDictionary:data];
    params[(__bridge id)kSecAttrLabel]=service;
    return SecItemAdd((__bridge CFDictionaryRef)params,NULL);
}
static BOOL valid(NSString *s) {
    if (![s hasPrefix:@"sk-"] || s.length<20 || s.length>1024) return NO;
    for (NSUInteger i=0;i<s.length;i++) {
        unichar ch=[s characterAtIndex:i];
        if (ch<33 || ch>126) return NO;
    }
    return YES;
}
static NSAlert *panel(NSString *heading,NSString *detail) {
    NSAlert *a=[NSAlert new]; a.messageText=heading; a.informativeText=detail;
    a.window.level=NSFloatingWindowLevel+1;
    return a;
}
static void note(NSString *heading,NSString *detail) {
    NSAlert *a=panel(heading,detail); [a addButtonWithTitle:@"OK"]; [a runModal];
}
static NSRunningApplication *running(void) {
    for(NSRunningApplication *a in [NSRunningApplication runningApplicationsWithBundleIdentifier:Bundle])
        if ([a.bundleURL.URLByResolvingSymlinksInPath.path isEqualToString:destination().URLByResolvingSymlinksInPath.path]) return a;
    return nil;
}
static void launch(NSString *key) {
    if (!verified()) {
        note(@"GlidePilot 0.11.3 could not be verified",@"Keep this launcher next to the original signed GlidePilot.app. No key was passed to an app.");
        return;
    }
    NSWorkspaceOpenConfiguration *cfg=[NSWorkspaceOpenConfiguration configuration];
    cfg.allowsRunningApplicationSubstitution=NO;
    cfg.createsNewApplicationInstance=YES;
    NSMutableDictionary *environment=[@{Account:key} mutableCopy];
    NSString *claude=nil;
    OSStatus status=loadKey(ClaudeService,&claude);
    if(status==noErr && valid(claude) && [claude hasPrefix:@"sk-ant-"])
        environment[ClaudeAccount]=claude;
    else if(status!=errSecItemNotFound)
        note(@"Anthropic key unavailable",@"OpenAI Live remains available. Claude needs a valid key in Settings.");
    cfg.environment=environment;
    __block BOOL done=NO,ok=NO;
    [[NSWorkspace sharedWorkspace] openApplicationAtURL:destination() configuration:cfg completionHandler:^(NSRunningApplication *app,NSError *err){
        dispatch_async(dispatch_get_main_queue(),^{
            ok=app!=nil && !err && [app.bundleIdentifier isEqualToString:Bundle];
            done=YES;
        });
    }];
    NSDate *limit=[NSDate dateWithTimeIntervalSinceNow:18];
    while(!done && [limit timeIntervalSinceNow]>0)
        [[NSRunLoop mainRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.05]];
    if(!ok) note(@"The key is saved",@"GlidePilot could not be opened. Quit GlidePilot and try GlidePilot Start again.");
}
static void manageClaude(void) {
    if(!verified()) { note(@"Cannot verify GlidePilot",@"Check the app beside this launcher."); return; }
    NSString *current=nil;
    OSStatus rc=loadKey(ClaudeService,&current);
    if(rc!=noErr && rc!=errSecItemNotFound) {
        note(@"Keychain access unavailable",@"Unlock the login keychain and try again."); return;
    }
    NSAlert *a=panel(@"Anthropic API key", @"Save this key in the local login Keychain for future launches. Open GlidePilot Start after quitting GlidePilot to load it. Your current session stays unchanged.");
    NSSecureTextField *field=[[NSSecureTextField alloc] initWithFrame:NSMakeRect(0,0,370,28)];
    field.placeholderString=@"Anthropic API key (sk-ant-…)";
    a.accessoryView=field; a.window.initialFirstResponder=field;
    [a addButtonWithTitle:@"Save in Keychain"]; [a addButtonWithTitle:@"Cancel"];
    if(current) [a addButtonWithTitle:@"Forget Key…"];
    NSInteger choice=[a runModal];
    if(choice==NSAlertThirdButtonReturn && current) {
        NSAlert *confirm=panel(@"Remove the saved Anthropic key?",@"This removes only the local saved copy. Quit GlidePilot to clear the current copy.");
        [confirm addButtonWithTitle:@"Cancel"]; [confirm addButtonWithTitle:@"Remove Key"];
        if([confirm runModal]==NSAlertSecondButtonReturn && SecItemDelete((__bridge CFDictionaryRef)query(ClaudeService))!=noErr)
            note(@"Could not remove key",@"Check Keychain Access.");
    }
    if(choice!=NSAlertFirstButtonReturn) return;
    NSString *value=[field.stringValue stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    field.stringValue=@"";
    if(!valid(value) || ![value hasPrefix:@"sk-ant-"]) {
        note(@"Key not saved",@"Enter an Anthropic API key beginning with sk-ant-."); return;
    }
    NSString *check=nil;
    if(saveKey(ClaudeService,value,current!=nil)!=noErr || loadKey(ClaudeService,&check)!=noErr || ![check isEqualToString:value])
        note(@"Could not verify the saved key",@"Check your login keychain.");
    else note(@"Anthropic key saved",@"Quit GlidePilot and reopen GlidePilot Start when ready to load it.");
}

static void run(BOOL manage) {
    if(!verified()) {
        note(@"GlidePilot 0.11.3 is missing or changed",@"Place GlidePilot Start beside the original GlidePilot.app from this release.");
        return;
    }
    NSString *key=nil;
    OSStatus rc=loadKey(Service,&key);
    if(rc!=errSecSuccess && rc!=errSecItemNotFound) {
        note(@"Keychain access unavailable",@"Unlock your login keychain or approve GlidePilot Start’s Keychain request, then reopen the launcher.");
        return;
    }
    BOOL exists=rc==errSecSuccess;
    NSRunningApplication *old=running();
    if([key hasPrefix:@"sk-ant-"]) key=nil;
    if(exists && !manage && valid(key) && old) {
        [old activateWithOptions:0]; return;
    }
    if(!exists || manage || !valid(key)) {
        NSString *detail=@"Enter your OpenAI project key once. GlidePilot Start saves it in your local login Keychain. Use this launcher each time to set OPENAI_API_KEY for GlidePilot 0.11.3. No paid session starts.";
        if(old) detail=[detail stringByAppendingString:@"\n\nSaving restarts 0.11.3 and ends any current session. Finish your work first."];
        NSAlert *a=panel(exists?@"Manage your GlidePilot key":@"Remember your GlidePilot key",detail);
        NSSecureTextField *field=[[NSSecureTextField alloc] initWithFrame:NSMakeRect(0,0,370,28)];
        field.placeholderString=@"OpenAI project key (sk-…)"; field.allowsEditingTextAttributes=NO;
        a.accessoryView=field; a.window.initialFirstResponder=field;
        [a addButtonWithTitle:old?@"Save & Restart":@"Save & Open"];
        [a addButtonWithTitle:@"Cancel"];
        if(exists) [a addButtonWithTitle:@"Forget Key…"];
        NSInteger choice=[a runModal];
        if(choice==NSAlertThirdButtonReturn && exists) {
            NSAlert *confirm=panel(@"Remove the saved key?",@"This removes only GlidePilot Start’s local Keychain entry. It cannot revoke the API key. Quit any open GlidePilot copies to clear their copies.");
            [confirm addButtonWithTitle:@"Cancel"]; [confirm addButtonWithTitle:@"Remove Key"];
            if([confirm runModal]==NSAlertSecondButtonReturn && SecItemDelete((__bridge CFDictionaryRef)query(Service))!=noErr)
                note(@"Keychain did not remove the key",@"Check Keychain Access for GlidePilot OpenAI API key.");
            return;
        }
        if(choice!=NSAlertFirstButtonReturn) return;
        key=[field.stringValue stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        field.stringValue=@"";
        if(!valid(key) || [key hasPrefix:@"sk-ant-"]) {note(@"Key not saved",@"Enter a single OpenAI project key beginning with sk- and try again.");return;}
        NSString *saved=nil;
        if(saveKey(Service,key,exists)!=noErr || loadKey(Service,&saved)!=noErr || ![key isEqualToString:saved]) {
            note(@"Could not verify the saved key",@"Check that your login keychain is unlocked. GlidePilot was left unchanged.");return;
        }
        if(old && !old.terminated) {
            [old terminate];
            NSDate *until=[NSDate dateWithTimeIntervalSinceNow:6];
            while(!old.terminated && until.timeIntervalSinceNow>0)
                [[NSRunLoop mainRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:.1]];
            if(!old.terminated) {
                note(@"Saved in Keychain",@"Finish closing GlidePilot 0.11.3 and open GlidePilot Start to load your saved key.");return;
            }
        }
    }
    launch(key);
}
static int selftest(void) {
    if(!verified()) {puts("Target validation failed");return 2;}
    puts("Signed target verified");
    NSString *name=[@"GlidePilot temporary test " stringByAppendingString:NSUUID.UUID.UUIDString];
    NSString *sample=NSUUID.UUID.UUIDString,*v=nil;
    OSStatus rc=saveKey(name,sample,NO);
    if(rc!=0){printf("Keychain test status %d\n",(int)rc);return 3;}
    BOOL ok=(loadKey(name,&v)==noErr && [v isEqualToString:sample]);
    NSString *next=NSUUID.UUID.UUIDString;
    ok=ok && saveKey(name,next,YES)==noErr && loadKey(name,&v)==noErr && [v isEqualToString:next];
    OSStatus removed=SecItemDelete((__bridge CFDictionaryRef)query(name));
    ok=ok && removed==noErr && loadKey(name,&v)==errSecItemNotFound;
    puts(ok?"Temporary item saved, verified, updated and removed":"Temporary item test failed");
    return ok?0:4;
}
int main(int argc,const char **argv) {
    @autoreleasepool {
        if(argc==2 && !strcmp(argv[1],"--verify-target")) return verified()?0:2;
        if(argc==2 && !strcmp(argv[1],"--self-test")) return selftest();
        if(argc==2 && !strcmp(argv[1],"--status")) {
            NSString *v=nil;
            BOOL ok=loadKey(Service,&v)==noErr && valid(v);
            puts(ok?"Saved key verified":"No verified key");
            return ok?0:1;
        }
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        NSMenu *menu=[NSMenu new],*edit=[NSMenu new];
        NSMenuItem *item=[menu addItemWithTitle:@"Edit" action:nil keyEquivalent:@""];
        item.submenu=edit;
        [edit addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];
        [edit addItemWithTitle:@"Select All" action:@selector(selectAll:) keyEquivalent:@"a"];
        [edit addItemWithTitle:@"Quit" action:@selector(terminate:) keyEquivalent:@"q"];
        NSApp.mainMenu=menu;
        [NSApp finishLaunching];
        [NSApp activateIgnoringOtherApps:YES];
        BOOL manage=([NSEvent modifierFlags]&NSEventModifierFlagOption)!=0 || (argc==2 && !strcmp(argv[1],"--manage"));
        if(argc==2 && !strcmp(argv[1],"--manage-claude")) manageClaude();
        else run(manage);
    }
    return 0;
}
