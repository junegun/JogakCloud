/* OpenJDK's launcher normally locates java.home using /proc/self/exe. The
 * signed APK runs bin/java through musl, so that link identifies the loader.
 * Keep only the logical JRE installation paths for launcher discovery. */
typedef unsigned long size_t;
extern char *getenv(const char *),*strcpy(char *,const char *),*strdup(const char *);
extern size_t strlen(const char *);
extern int strcmp(const char *,const char *),strncmp(const char *,const char *,size_t);
extern void *memcpy(void*,const void*,size_t),*dlsym(void*,const char *);
static int executable(char *dest) {
    const char *p=getenv("JAVA_HOME");
    if(!p||p[0]!='/'||strlen(p)>960)return 0;
    strcpy(dest,p);
    strcpy(dest+strlen(dest),"/bin/java");
    return 1;
}
long readlink(const char *path,char *out,size_t length){
    char bin[1024];
    if(!strcmp(path,"/proc/self/exe")&&executable(bin)){
        size_t n=strlen(bin);if(n>length)n=length;
        memcpy(out,bin,n);
        return (long)n;
    }
    long (*real)(const char*,char*,size_t)=dlsym((void*)-1,"readlink");
    return real(path,out,length);
}
char *realpath(const char *path,char *out){
    const char *home=getenv("JAVA_HOME");
    char bin[1024];
    if(path&&!strcmp(path,"/proc/self/exe")&&executable(bin))
        return out?strcpy(out,bin):strdup(bin);
    if(path&&home&&*home=='/'&&!strncmp(path,home,strlen(home))&&path[strlen(home)]=='/'){
        const char *suffix=path+strlen(home);
        if(!strcmp(suffix,"/bin/java")||!strcmp(suffix,"/lib/libjli.so")||
           !strcmp(suffix,"/lib/server/libjvm.so")||!strcmp(suffix,"/lib/libjava.so"))
            return out?strcpy(out,path):strdup(path);
    }
    char *(*real)(const char*,char*)=dlsym((void*)-1,"realpath");
    return real(path,out);
}
