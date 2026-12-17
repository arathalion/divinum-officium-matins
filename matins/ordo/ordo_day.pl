#!/usr/bin/perl
# Dump Divinum Officium's calendar decision for one or more dates (MM-DD-YYYY)
# as one JSON object per line.
#
#   perl matins/ordo/ordo_day.pl web/cgi-bin/horas "Divino Afflatu - 1954" 12-15-2027 [...]
use utf8;
use strict;
no strict 'vars';
my $H;
BEGIN { require Cwd; $H = Cwd::abs_path(shift @ARGV); unshift @INC, "$H/.."; }
use FindBin;
BEGIN { $FindBin::Bin = $H; }
our $Bin = $H;
use POSIX;
use CGI;
use CGI::Cookie;
use File::Basename;
use Time::Local;
use JSON::PP;
use DivinumOfficium::Main qw(liturgical_color);
use DivinumOfficium::Directorium qw(get_from_directorium dirge);
use DivinumOfficium::Date qw(ydays_to_date);
use DivinumOfficium::RunTimeOptions qw(check_version);

our ($error, $debug, @dayname, $winner, $commemoratio, $scriptura, $commune, $communetype, $rank, $vespera);
our (%winner, %commemoratio, %scriptura, %commune, $rule, $communerule, $duplex, $initia, $dayofweek);
our ($border, $smallblack, $smallfont);

my $version_arg = shift @ARGV;
our $q = CGI->new({version => $version_arg, lang1 => 'Latin', lang2 => 'English'});

require "$H/../DivinumOfficium/SetupString.pl";
require "$H/horascommon.pl";
require "$H/specmatins.pl";
require "$H/../DivinumOfficium/dialogcommon.pl";
require "$H/webdia.pl";
require "$H/../DivinumOfficium/setup.pl";
require "$H/monastic.pl";
chdir $H;

getini("horas");
loadsetup('');
set_runtime_options('general');
our $votive = 'Hodie';
set_runtime_options('parameters');
our $version = check_version($version_arg) or die "unknown version $version_arg\n";
our $version1 = $version;
our $lang1 = 'Latin';
our $dioecesis = 'Generale';

binmode(STDOUT, ':encoding(utf-8)');
my $json = JSON::PP->new->canonical;

for my $date (@ARGV) {
  our ($day, $month, $year, @commemoentries, $commemoratio1, %commemoratio1, $C10, $hora);
  ($month, $day, $year) = split('-', $date);
  $dayofweek = day_of_week($day, $month, $year);
  @dayname = (getweek($day, $month, $year, 0, 0), '', '');
  $C10 = 'C10';
  $hora = 'Laudes';
  occurrence($day, $month, $year, $version, $dioecesis, 0);
  %winner = %{officestring($lang1, $winner, 0)};
  my $headline = setheadline();
  my %out = (
    date => $date,
    week => $dayname[0],
    winner => $winner,
    headline => $headline,
    comm_line => $dayname[2],
    commemoratio => $commemoratio,
    commemoentries => [@commemoentries],
    scriptura => $scriptura,
    rank => $rank,
    rank_field => $winner{Rank},
    rule => $winner{Rule},
    initia => $initia ? 1 : 0,
    dirge => dirge($version, 'Laudes', $day, $month, $year, $dioecesis) ? 1 : 0,
    has_lectio1 => exists($winner{Lectio1}) ? 1 : 0,
  );
  $hora = 'Vespera';
  concurrence($day, $month, $year, $version, $dioecesis);
  $out{vespera_line} = $dayname[2];
  $out{vespera_winner} = $winner;
  $out{vespera_commemoentries} = [@commemoentries];
  print $json->encode(\%out), "\n";
}
