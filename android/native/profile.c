/* APK launch stub. The caller supplies a private runtime root via JOGAK_TOOLS.
   TOOL is a literal relative path selected by the APK build. */
__asm__(".text\n.global _start\n_start:\nmov x0, sp\nbl launch\nmov x8,#93\nsvc #0\n");

static int append(char *s,const char *base,const char *suffix){
    unsigned i=0;
    while(*base&&i<700)s[i++]=*base++;
    if(*base)return -1;
    while(*suffix)s[i++]=*suffix++;
    s[i]=0;
    return (int)i;
}
__attribute__((used)) static int launch(unsigned long *stack) {
    unsigned long count=*stack;
    if(!count||count>1024)return 126;
    char **argv=(char **)(stack+1), **env=argv+count+1;
    const char *home=0;
    for(char **e=env;*e;e++){
        const char *tag="JOGAK_TOOLS=",*p=*e;
        while(*tag && *p==*tag){p++;tag++;}
        if(!*tag)home=p;
    }
    if(!home || *home!='/')return 125;
    char loader[1024],libs[4096],bin[1024];
    if(append(loader,home,"/lib/ld-musl-aarch64.so.1")<0)return 125;
    int n=append(libs,home,"/lib:");
    n+=append(libs+n,home,"/usr/lib:");
    n+=append(libs+n,home,"/usr/lib/jvm/java-17-openjdk/lib:");
    append(libs+n,home,"/usr/lib/jvm/java-17-openjdk/lib/server");
    append(bin,home,TOOL);
    char *args[1040];int i=0;
#if defined(NODE) || defined(JVM)
    char *child[1026];
    char search[4096];
    int len=append(search,"LD_LIBRARY_PATH=","");
#ifdef NODE
    append(search+len,home,"/termux/lib");
    if(append(loader,home,TOOL)<0)return 125;
#else
    /* Set the exact OpenJDK musl launcher prefix before exec. Preserve
       its literal ../lib component to avoid an unnecessary JRE re-exec. */
    len+=append(search+len,home,"/usr/lib/jvm/java-17-openjdk/lib/server:");
    len+=append(search+len,home,"/usr/lib/jvm/java-17-openjdk/lib:");
    len+=append(search+len,home,"/usr/lib/jvm/java-17-openjdk/../lib:");
    len+=append(search+len,home,"/usr/lib:");
    append(search+len,home,"/lib");
#endif
    child[0]=search;
    unsigned e=1;
    for(char **v=env;*v;v++){
        const char *tag="LD_LIBRARY_PATH=",*p=*v;
        while(*tag && *p==*tag){p++;tag++;}
        if(*tag){
            if(e>=1024)return 125;
            child[e++]=*v;
        }
    }
    child[e]=0;
    env=child;
#endif
#ifdef NODE
    args[i++]=loader;
#else
    args[i++]=loader; args[i++]="--library-path"; args[i++]=libs;
#ifdef JVM
    char layout[1024];
    append(layout,home,"/lib/javahome.so");
    args[i++]="--preload";args[i++]=layout;
#endif
    args[i++]="--argv0";args[i++]=bin;args[i++]=bin;
#ifdef JVM
    args[i++]="-XX:ActiveProcessorCount=2";
    args[i++]="-XX:+UseSerialGC";
    args[i++]="-XX:-UsePerfData";
    args[i++]="-Xms8m";
    args[i++]="-Xmx128m";
#endif
#endif
    for(unsigned j=1;j<=count;j++)args[i++]=argv[j];
    register char *x0 __asm__("x0")=loader;
    register char **x1 __asm__("x1")=args;
    register char **x2 __asm__("x2")=env;
    register long nr __asm__("x8")=221;
    __asm__ volatile ("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(nr):"memory");
    return 127;
}
