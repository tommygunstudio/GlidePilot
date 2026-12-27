#import <Foundation/Foundation.h>
#import <Security/Security.h>

@interface GPKeychain : NSObject
+ (NSString *)readKey:(NSString *)provider;
+ (BOOL)saveKey:(NSString *)key forProvider:(NSString *)provider;
+ (BOOL)forgetKey:(NSString *)provider;
@end
