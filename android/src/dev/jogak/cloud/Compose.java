package dev.jogak.cloud;

import java.util.*;
import java.util.regex.*;
import java.nio.charset.StandardCharsets;

/** Small, fail-closed subset. A document is fully checked before any start is requested. */
final class Compose {
    private static final Pattern SERVICE=Pattern.compile("  ([A-Za-z0-9][A-Za-z0-9_.-]{0,62}):");
    private static final Pattern IMAGE=Pattern.compile("    image: +(['\"]?)(?:docker.io/library/)?(nginx|redis|postgres|mysql)(?::([\\w.-]+))?\\1");
    private static final Map<String,String> TAGS=new HashMap<>();
    static {
        TAGS.put("nginx","1.28.3-alpine");
        TAGS.put("redis","8.0.4-alpine");
        TAGS.put("postgres","16.16-alpine");
        TAGS.put("mysql","8.4.13");
    }
    private static void check(boolean b){if(!b)throw new IllegalArgumentException("invalid");}

    static Set<String> parse(String yaml) {
        if(yaml.getBytes(StandardCharsets.UTF_8).length>8192)throw new IllegalArgumentException("limit");
        boolean root=false;
        Map<String,String> images=new LinkedHashMap<>();
        Map<String,Set<String>> graph=new LinkedHashMap<>();
        String key=null;
        Set<String> block=null;
        for(String line:yaml.split("\\r?\\n")) {
            check(!line.contains("\t"));
            line=line.replaceFirst("(?:^| +)#.*$","").replaceFirst(" +$","");
            if(line.isEmpty())continue;
            if(!root){check("services:".equals(line));root=true;continue;}
            if(block!=null&&line.startsWith("      - ")){
                dependency(block,line.substring(8));continue;
            }
            if(block!=null){check(!block.isEmpty());block=null;}
            Matcher service=SERVICE.matcher(line);
            if(service.matches()){
                key=service.group(1);
                check(!images.containsKey(key)&&images.size()<4);
                images.put(key,null);
                continue;
            }
            check(key!=null);
            if(line.startsWith("    depends_on:")){
                check(!graph.containsKey(key));
                Set<String> deps=new LinkedHashSet<>();
                graph.put(key,deps);
                String list=line.substring(15);
                if(list.isEmpty()){block=deps;continue;}
                check(list.startsWith(" [")&&list.endsWith("]"));
                for(String v:list.substring(2,list.length()-1).split(",",-1))dependency(deps,v.trim());
                continue;
            }
            Matcher image=IMAGE.matcher(line);
            check(image.matches()&&images.get(key)==null);
            String name=image.group(2), tag=image.group(3);
            check(tag==null||tag.equals(TAGS.get(name))||tag.equals(TAGS.get(name).replace("-alpine","")));
            check(!images.containsValue(name));
            images.put(key,name);
        }
        check(root&&!images.isEmpty()&&!images.containsValue(null)&&(block==null||!block.isEmpty()));
        Set<String> order=new LinkedHashSet<>();
        for(String service:images.keySet())visit(service,graph,images,new HashSet<String>(),order);
        return order;
    }

    private static void dependency(Set<String> deps,String value){
        check(value.matches("[A-Za-z0-9][A-Za-z0-9_.-]{0,62}")&&deps.add(value));
    }

    private static void visit(String key,Map<String,Set<String>> graph,Map<String,String> images,
                              Set<String> active,Set<String> result){
        check(images.containsKey(key)&&active.add(key));
        if(graph.containsKey(key))for(String d:graph.get(key))visit(d,graph,images,active,result);
        active.remove(key);
        result.add(images.get(key));
    }
}
