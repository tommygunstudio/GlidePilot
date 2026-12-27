// Run twice with an isolated service namespace to test persistence across launches.
#ifndef GP_TEST_NAMESPACE
#error "Use a unique temporary Keychain service prefix"
#endif
#import "keychain.h"
#include <assert.h>
int main(int argc, char **argv) {
    @autoreleasepool {
        Class store = NSClassFromString(@"GPKeychain");
        assert(store && argc == 2 && [@GP_TEST_NAMESPACE length] > 16);
        NSString *a = @"sk-proj-fixture-only-00000000", *b = @"sk-ant-fixture-only-11111111";
        if (!strcmp(argv[1], "save")) {
            assert([[store readKey:@"OpenAI"] isEqual:@""]);
            assert([[store readKey:@"Anthropic"] isEqual:@""]);
            assert([store saveKey:a forProvider:@"OpenAI"]);
            assert([store saveKey:b forProvider:@"Anthropic"]);
            puts("Both temporary items saved and verified");
        } else {
            assert(!strcmp(argv[1], "verify"));
            assert([[store readKey:@"OpenAI"] isEqual:a]);
            assert([[store readKey:@"Anthropic"] isEqual:b]);
            assert([store saveKey:[b stringByAppendingString:@"2"] forProvider:@"Anthropic"]);
            assert([[store readKey:@"OpenAI"] isEqual:a]);
            assert([store forgetKey:@"OpenAI"]);
            assert([[store readKey:@"OpenAI"] isEqual:@""]);
            assert([[store readKey:@"Anthropic"] isEqual:[b stringByAppendingString:@"2"]]);
            assert([store forgetKey:@"Anthropic"]);
            assert([[store readKey:@"Anthropic"] isEqual:@""]);
            puts("Relaunch, update, separation and cleanup verified");
        }
    }
    return 0;
}
