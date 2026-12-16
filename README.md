# Custom VPC on AWS

This is one of my AWS practice projects. I built a VPC from scratch (not with the "VPC and more" wizard) so I could actually see how each piece connects. The setup has a web server in a public subnet and a database server in a private subnet, spread over two availability zones in Mumbai (ap-south-1).

## Architecture

```mermaid
flowchart TB
    Internet((Internet))
    IGW[Internet Gateway]

    subgraph VPC["VPC 10.0.0.0/16 (ap-south-1)"]
        subgraph PUB["Public subnets - public-rt"]
            WEB["web-server<br/>public-subnet-1a<br/>10.0.1.0/24"]
            PUB2["public-subnet-1b<br/>10.0.2.0/24"]
            NAT["NAT Gateway<br/>+ Elastic IP"]
        end
        subgraph PRIV["Private subnets - private-rt"]
            DB["db-server (no public IP)<br/>private-subnet-1a<br/>10.0.11.0/24"]
            PRIV2["private-subnet-1b<br/>10.0.12.0/24"]
        end
    end

    Internet <--> IGW
    IGW <--> WEB
    WEB -- "ping / port 3306" --> DB
    DB -- "outbound only" --> NAT
    NAT --> IGW
```

I used 10.0.1.x and 10.0.2.x for public and 10.0.11.x and 10.0.12.x for private so it's easy to tell them apart at a glance.

## Traffic flow

How a request from the private db-server reaches the internet (this is what the `curl` test proves):

```mermaid
flowchart LR
    A["db-server<br/>10.0.11.x"] --> B["private-rt<br/>0.0.0.0/0 -> NAT"]
    B --> C["NAT Gateway<br/>(public subnet)"]
    C --> D["public-rt<br/>0.0.0.0/0 -> IGW"]
    D --> E[Internet Gateway]
    E --> F((google.com))
    F -. "reply comes back the same way" .-> A
```

And the other direction. Nobody on the internet can start a connection to the db-server, because it has no public IP and the NAT only allows outbound traffic.

## Step by step flow

```mermaid
flowchart LR
    S1["1. VPC<br/>10.0.0.0/16"] --> S2["2. 4 subnets<br/>2 public, 2 private"]
    S2 --> S3["3. IGW +<br/>public-rt"]
    S3 --> S4["4. NAT +<br/>private-rt"]
    S4 --> S5["5. Security<br/>groups"]
    S5 --> S6["6. IAM role<br/>for SSM"]
    S6 --> S7["7. Launch<br/>web + db EC2"]
    S7 --> S8["8. Session<br/>Manager"]
    S8 --> S9["9. Test<br/>curl + ping"]
```

## Security group rules

```mermaid
flowchart LR
    Any["Anywhere<br/>0.0.0.0/0"] -- "HTTP 80" --> W["web-sg<br/>(web-server)"]
    W -- "MySQL 3306<br/>+ ICMP (ping)" --> D["db-sg<br/>(db-server)"]
```

`db-sg` only trusts `web-sg` (I used the security group as the source instead of an IP), so nothing else can reach the database server.

## What I did

1. Made the VPC with 10.0.0.0/16 and turned on DNS hostnames.
2. Created the 4 subnets. For the public ones I enabled auto-assign public IP.
3. Created an internet gateway, attached it to the VPC, and made a route table (`public-rt`) with `0.0.0.0/0` pointing to the IGW. Associated the two public subnets with it.
4. Created a NAT gateway inside a public subnet with a new elastic IP. Made `private-rt` with `0.0.0.0/0` pointing to the NAT and associated the two private subnets.
5. Made two security groups. `web-sg` allows HTTP 80 from anywhere. `db-sg` allows 3306 only from `web-sg` (I picked the security group as the source, not an IP).
6. Made an IAM role `EC2-SSM-Role` with `AmazonSSMManagedInstanceCore` so Session Manager works.
7. Launched `web-server` in the public subnet and `db-server` in the private subnet with auto-assign public IP disabled. No key pair for either, since I used Session Manager.
8. Connected to both through Session Manager and tested things.

## Testing

From the db-server I ran:

```
curl -I https://google.com
```

It came back with a 301, so the private server can reach the internet through the NAT even though it has no public IP of its own.

Then I wanted to check that the two servers can actually talk to each other, so I added an ICMP rule in `db-sg` (source `web-sg`) and pinged the db-server's private IP from the web-server.

## Screenshots

VPC resource map
![resource map](screenshots/01-vpc-resource-map.png)

Public route table
![public rt](screenshots/02-public-route-table.png)

Private route table
![private rt](screenshots/03-private-route-table.png)

Subnets
![subnets](screenshots/04-subnets.png)

EC2 instances (only the web server has a public IP)
![ec2](screenshots/05-ec2-instances.png)

curl from the private server
![curl](screenshots/06-curl-from-private.png)

ping from web to db
![ping](screenshots/07-ping-web-to-db.png)

## Things that went wrong

- **The SSM policy didn't show up in the IAM search.** I created the role first and attached the policy afterwards, that worked.
- **EC2 launch failed at "Creating security groups".** The launch wizard was trying to create a new security group. Choosing "select existing security group" and picking `web-sg` fixed it.
- **Ping showed 0.02 ms.** That looked too fast and it was, I was running ping inside the db-server and pinging its own IP. Running it from the web-server gave the real number.
- **Ping from db to web just hung.** `web-sg` had no ICMP rule for that direction. I only allowed web -> db, so I tested in that direction.
- **Typing just the IP gave "command not found".** I forgot to write `ping` before it, silly mistake.

## What I learned

The thing that clicked for me is that a "public subnet" isn't special on its own. It's public only because its route table sends traffic to an internet gateway. The private subnet looks the same, it just routes to a NAT instead. Also learned that NAT only works one way (outbound), and that ping and database traffic need their own separate security group rules.

Session Manager was also nice. No key pair, no port 22 open, and it still gave me a shell.

## Cost and cleanup

The NAT gateway costs money per hour, so I deleted everything once I had my screenshots: terminated the instances, deleted the NAT gateway, released the elastic IP, then removed the IGW, subnets, route tables, security groups and finally the VPC.
