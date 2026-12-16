package dev.jogak.cloud;

import java.util.Arrays;
import java.util.LinkedHashSet;

public final class ComposeTest {
    static void reject(String yaml) {
        try {Compose.parse(yaml);throw new AssertionError("Unsupported Compose request accepted");}
        catch(IllegalArgumentException expected){}
    }
    public static void main(String[] args){
        String all="# Loaded by the private owner dashboard\nservices:\n  web:\n    image: nginx:1.28.3-alpine\n"
            +"  a:\n    image: \"redis:8.0.4-alpine\" # cache\n  data:\n    image: postgres\n"
            +"  sql:\n    image: 'docker.io/library/mysql:8.4.13'\n";
        if(!Compose.parse(all).equals(new LinkedHashSet<>(Arrays.asList("nginx","redis","postgres","mysql"))))
            throw new AssertionError();
        for(String value:new String[]{"", "services:", "services:\n  test:\n", all+"    ports: []",
                all+"  web:\n    image: nginx", all+"  new:\n    image: redis",
                all.replace("postgres","postgres:latest"),all.replace("mysql:8.4.13","mysql:5.7"),
                all.replace("image: nginx","build: nginx"),all.replace("    image: postgres","\timage: postgres"),
                all.replace("postgres","user/postgres"),all.replace("    image: postgres","    command: 'ls'"),
                all.replace("data:","web:"),all+"#"+new String(new char[8192])})reject(value);
        String deps="services:\n  front:\n    image: nginx\n    depends_on: [cached, db]\n"
            +"  cached:\n    depends_on:\n      - db\n    image: redis\n  db:\n    image: postgres\n";
        if(!String.join(",",Compose.parse(deps)).equals("postgres,redis,nginx"))throw new AssertionError();
        reject(deps.replace(" - db"," - unknown"));
        reject(deps.replace(" - db"," - front"));
        reject(deps.replace("[cached, db]","[cached, cached]"));
        reject(deps.replace("      - db\n",""));
        System.out.println("Compose profiles, dependency order and unsupported field checks passed");
    }
}
